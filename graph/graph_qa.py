# File: graph/graph_qa.py
# Purpose: Graph-aware QA over extracted graph context.
from openai import AsyncOpenAI, AsyncAzureOpenAI
import config, json, logging
log=logging.getLogger(__name__)
class GraphQA:
    def __init__(self):
        self.client=AsyncAzureOpenAI(api_key=config.OPENAI_API_KEY, azure_endpoint=config.OPENAI_API_BASE, api_version=config.OPENAI_API_VERSION) if config.OPENAI_API_BASE and config.OPENAI_API_VERSION else AsyncOpenAI(api_key=config.OPENAI_API_KEY)
    async def answer(self, question:str, graph:dict):
        try:
            ctx=json.dumps(graph, ensure_ascii=False)[:12000]
            r=await self.client.chat.completions.create(model=config.OPENAI_CHAT_MODEL, messages=[{'role':'system','content':'Answer using only the graph JSON context.'},{'role':'user','content':f'Graph: {ctx}\nQuestion: {question}'}])
            return r.choices[0].message.content or ''
        except Exception as e: log.error('graph_qa.answer q=%s error=%s', question[:80], e); return 'Unable to answer from graph context.'
