# File: storage/workspace_manager.py
# Purpose: Create and manage local workspace directories.
from pathlib import Path
import logging
import config
log=logging.getLogger(__name__)
class WorkspaceManager:
    def __init__(self):
        self.root=config.WORKSPACE_DIR
        self.documents=self.root/'documents'; self.graphs=self.root/'graphs'; self.indexes=self.root/'indexes'; self.visualizations=self.root/'visualizations'; self.reports=self.root/'reports'
        for d in [self.documents,self.graphs,self.indexes,self.visualizations,self.reports,config.DATA_DIR,config.LIGHTRAG_WORKING_DIR]:
            try: d.mkdir(parents=True, exist_ok=True)
            except OSError as e: log.error('workspace_manager.__init__ dir=%s error=%s', d, e)
    def save_upload(self, file_name:str, data:bytes)->Path:
        safe_file_name = Path(file_name).name
        path = self.documents / safe_file_name
        try:
            path.write_bytes(data)
            log.info('workspace_manager.save_upload file=%s bytes=%s status=SUCCESS path=%s', safe_file_name, len(data), path)
            return path
        except OSError as e:
            log.error('workspace_manager.save_upload file=%s bytes=%s status=FAILED error=%s', safe_file_name, len(data), e, exc_info=True)
            raise # Re-raise the exception after logging
