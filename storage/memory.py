# File: storage/memory.py
# Purpose: Simple conversation history memory persisted to JSON.
import json, time, logging
import config
log=logging.getLogger(__name__)
class Memory:
    def __init__(self): self.path=config.WORKSPACE_DIR/'reports'/'memory.json'; self.path.parent.mkdir(parents=True, exist_ok=True)
    async def add(self, role, content):
        data=await self.list(); data.append({'ts':time.time(),'role':role,'content':content})
        try: self.path.write_text(json.dumps(data[-100:], indent=2), encoding='utf-8')
        except OSError as e: log.error('memory.add error=%s', e)
    async def list(self):
        try: return json.loads(self.path.read_text()) if self.path.exists() else []
        except (OSError, json.JSONDecodeError) as e: log.error('memory.list error=%s', e); return []
