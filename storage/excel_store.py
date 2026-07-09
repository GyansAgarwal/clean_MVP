# File: storage/excel_store.py
# Purpose: Safe Excel metadata store with schema auto-creation, validation and backups.
from __future__ import annotations
from pathlib import Path
import shutil, logging, uuid
from datetime import datetime, timezone
from typing import Any, Dict, List
import pandas as pd
from openpyxl import Workbook, load_workbook
log=logging.getLogger(__name__)
SCHEMAS={
 'seed_graph_store.xlsx':{
  'seed_graphs':['seed_graph_id','domain_name','description','status','quality_score','created_at','updated_at'],
  'seed_nodes':['node_id','seed_graph_id','canonical_name','aliases','description','mandatory_flag','node_type'],
  'seed_relationships':['rel_id','seed_graph_id','source_node_id','target_node_id','relationship_type','reverse_relationship_type','direction','weight','description','allowed_flag'],
  'seed_traversal_paths':['path_id','seed_graph_id','start_node_type','end_node_type','path_description','allowed_relationships']},
 'workspace_metadata.xlsx':{
   'documents':['doc_id','file_name','file_hash','text_hash','pdf_content_hash','document_embedding','status','lifecycle_status','domain','seed_graph_id','version','logical_document_name','version_type','version_value','parent_doc_id','created_at','updated_at'],
   'chunks':['chunk_id','doc_id','chunk_hash','chunk_index','text','chunk_embedding','status','embedding_status','graph_status','active','created_at'],
  'graph_versions':['version_id','doc_id','seed_graph_id','confidence','created_at','status']},
 'alignment_mapping.xlsx':{'mappings':['mapping_id','raw_term','canonical_name','seed_graph_id','confidence','source_doc_id','source_chunk_id','review_status','created_at']},
 'domain_detection_scores.xlsx':{'scores':['score_id','doc_id','seed_graph_id','domain_embedding_similarity','entity_overlap_score','relationship_overlap_score','keyword_match_score','graph_structure_similarity','seed_quality_score','final_seed_score','created_at']},
 'review_queue.xlsx':{'queue':['queue_id','mapping_id','raw_term','suggested_canonical','confidence','review_status','reviewer_notes','created_at']}}
def now(): return datetime.now(timezone.utc).isoformat()
def new_id(prefix): return f'{prefix}_{uuid.uuid4().hex[:12]}'
class ExcelStore:
    def __init__(self, path:Path):
        self.path=Path(path); self.path.parent.mkdir(parents=True, exist_ok=True); self.schemas=SCHEMAS.get(self.path.name,{})
        self.ensure_file()
    def ensure_file(self):
        try:
            if not self.path.exists():
                wb=Workbook(); ws=wb.active; ws.title='__init__'; wb.save(self.path)
            for sheet, cols in self.schemas.items(): self.ensure_sheet(sheet, cols)
            wb=load_workbook(self.path)
            if '__init__' in wb.sheetnames and len(wb.sheetnames)>1: del wb['__init__']; wb.save(self.path)
        except PermissionError as e: raise PermissionError(f'Excel file locked: {self.path}. Close it and retry.') from e
        except OSError as e: log.error('excel_store.ensure_file path=%s error=%s', self.path, e)
    def ensure_sheet(self, sheet:str, columns:List[str]):
        try:
            wb=load_workbook(self.path)
            if sheet not in wb.sheetnames:
                ws=wb.create_sheet(sheet); ws.append(columns)
            else:
                ws=wb[sheet]; existing=[c.value for c in ws[1]] if ws.max_row>=1 else []
                for col in columns:
                    if col not in existing: ws.cell(row=1,column=len(existing)+1,value=col); existing.append(col)
            wb.save(self.path)
        except PermissionError as e: raise PermissionError(f'Excel file locked: {self.path}. Close it and retry.') from e
    def validate(self, sheet):
        cols=self.schemas.get(sheet, [])
        if cols: self.ensure_sheet(sheet, cols)
    def backup(self):
        if self.path.exists(): shutil.copy2(self.path, self.path.with_suffix(self.path.suffix+'.bak'))
    def read(self, sheet:str)->pd.DataFrame:
        try:
            self.validate(sheet)
            return pd.read_excel(self.path, sheet_name=sheet, engine='openpyxl', dtype=str).fillna('')
        except PermissionError as e: raise PermissionError(f'Excel file locked: {self.path}. Close it and retry.') from e
        except (ValueError, FileNotFoundError, OSError) as e:
            log.error('excel_store.read sheet=%s path=%s error=%s', sheet, self.path, e); return pd.DataFrame(columns=self.schemas.get(sheet,[]))
    def write(self, sheet:str, df:pd.DataFrame):
        try:
            self.validate(sheet); self.backup()
            cols=self.schemas.get(sheet, list(df.columns))
            for c in cols:
                if c not in df.columns: df[c]=None
            with pd.ExcelWriter(self.path, engine='openpyxl', mode='a', if_sheet_exists='replace') as writer:
                df[cols].to_excel(writer, sheet_name=sheet, index=False)
        except PermissionError as e: raise PermissionError(f'Excel file locked: {self.path}. Close it and retry.') from e
        except (OSError, ValueError) as e: log.error('excel_store.write sheet=%s error=%s', sheet, e)
    def append(self, sheet:str, rows:List[Dict[str,Any]]):
        if not rows: return
        df=self.read(sheet); add=pd.DataFrame(rows)
        self.write(sheet, pd.concat([df, add], ignore_index=True))

    def batch_append(self, sheet_name: str, data_list: list):
        if not data_list:
            return
        try:
            df_new = pd.DataFrame(data_list)
            self.validate(sheet_name)
            
            # Read existing data
            try:
                df_existing = pd.read_excel(self.path, sheet_name=sheet_name, engine='openpyxl', dtype=str).fillna('')
                df_combined = pd.concat([df_existing, df_new], ignore_index=True)
            except Exception: # Sheet might not exist or be empty
                df_combined = df_new

            self.backup()
            with pd.ExcelWriter(self.path, engine='openpyxl', mode='a', if_sheet_exists='replace') as writer:
                df_combined.to_excel(writer, sheet_name=sheet_name, index=False)
            log.info(f"Successfully batch appended {len(data_list)} items to sheet '{sheet_name}' in {self.path}")
        except PermissionError as e: raise PermissionError(f'Excel file locked: {self.path}. Close it and retry.') from e
        except Exception as e:
            log.error(f"Failed to batch append to sheet '{sheet_name}' in {self.path}: {e}")