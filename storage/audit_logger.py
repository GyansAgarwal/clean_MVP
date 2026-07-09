# File: storage/audit_logger.py
# Purpose: Append-only audit log writer.
import json, time, logging
import config
log=logging.getLogger(__name__)
class AuditLogger:
    async def log(self, event:str, payload:dict=None):
        p=config.WORKSPACE_DIR/'reports'/'audit.log'; p.parent.mkdir(parents=True, exist_ok=True)
        try:
            with p.open('a', encoding='utf-8') as f: f.write(json.dumps({'ts':time.time(),'event':event,'payload':payload or {}}, ensure_ascii=False)+'\n')
        except OSError as e: log.error('audit_logger.log event=%s error=%s', event, e)
