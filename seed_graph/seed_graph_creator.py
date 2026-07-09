# File: seed_graph/seed_graph_creator.py
# Purpose: Pre-populate Excel seed graph store with banking, healthcare, and travel domains.
import asyncio, logging
import config
from storage.excel_store import ExcelStore, now
from rag.embedding_manager import EmbeddingManager
log=logging.getLogger(__name__)
DOMAINS={
'banking':{'desc':'Banking customers, accounts, loans, cards and transactions','domain_summary':'Banking domain including customers, accounts, loans, cards, and transactions.','nodes':['Customer|client,account holder,borrower|Person or organisation using financial services|YES|Party','Account|bank account,savings,current account|Financial account|YES|Product','Loan|credit,mortgage,advance|Borrowed financial product|NO|Product','Transaction|payment,transfer,deposit,withdrawal|Movement of money|YES|Event','Card|debit card,credit card,plastic|Payment card|NO|Instrument','Branch|office,bank branch|Physical bank branch|NO|Location'],'rels':['Customer|Account|OWNS|OWNED_BY|OUT|1.0|Customer owns account|YES','Customer|Loan|BORROWS|BORROWED_BY|OUT|0.9|Customer borrows loan|YES','Account|Transaction|HAS_TRANSACTION|POSTED_TO|OUT|1.0|Account has transaction|YES','Customer|Card|HOLDS|HELD_BY|OUT|0.8|Customer holds card|YES','Branch|Account|SERVICES|SERVICED_BY|OUT|0.6|Branch services account|YES'],'paths':['Party|Event|Customer to transactions via account|OWNS,HAS_TRANSACTION','Product|Event|Account to transaction flow|HAS_TRANSACTION']}
,
'healthcare':{'desc':'Healthcare patients, providers, encounters, diagnoses and medications','domain_summary':'Healthcare domain including patients, providers, encounters, diagnoses, and medications.','nodes':['Patient|member,person,beneficiary|Care recipient|YES|Person','Provider|doctor,physician,clinician,hospital|Care provider|YES|Organization','Encounter|visit,appointment,admission|Care interaction|YES|Event','Diagnosis|condition,disease,problem|Clinical diagnosis|NO|ClinicalConcept','Medication|drug,prescription,medicine|Medication prescribed|NO|ClinicalConcept','Claim|bill,insurance claim|Payment claim|NO|FinancialRecord'],'rels':['Patient|Encounter|HAS_ENCOUNTER|ENCOUNTER_OF|OUT|1.0|Patient has encounter|YES','Provider|Encounter|PERFORMS|PERFORMED_BY|OUT|0.9|Provider performs encounter|YES','Encounter|Diagnosis|RESULTS_IN|DIAGNOSIS_FOR|OUT|0.8|Encounter creates diagnosis|YES','Provider|Medication|PRESCRIBES|PRESCRIBED_BY|OUT|0.7|Provider prescribes medication|YES','Patient|Claim|HAS_CLAIM|CLAIM_OF|OUT|0.6|Patient has claim|YES'],'paths':['Person|ClinicalConcept|Patient to diagnosis through encounter|HAS_ENCOUNTER,RESULTS_IN','Organization|ClinicalConcept|Provider to medication|PRESCRIBES']},
'travel':{'desc':'Travel bookings, passengers, flights, hotels and itineraries','domain_summary':'Travel domain including bookings, passengers, flights, hotels, and itineraries.','nodes':['Passenger|traveler,customer,guest|Person travelling|YES|Person','Booking|reservation,pnr,ticket|Travel booking|YES|Record','Flight|airline segment,aircraft trip|Air travel segment|NO|Transport','Hotel|accommodation,stay,room|Hotel stay|NO|Lodging','Payment|fare,payment transaction|Travel payment|NO|Event','Destination|city,airport,location|Travel destination|YES|Location'],'rels':['Passenger|Booking|MAKES|MADE_BY|OUT|1.0|Passenger makes booking|YES','Booking|Flight|INCLUDES_FLIGHT|FLIGHT_IN_BOOKING|OUT|0.9|Booking includes flight|YES','Booking|Hotel|INCLUDES_HOTEL|HOTEL_IN_BOOKING|OUT|0.8|Booking includes hotel|YES','Booking|Payment|PAID_BY|PAYS_FOR|OUT|0.8|Booking paid by payment|YES','Flight|Destination|ARRIVES_AT|ARRIVAL_FOR|OUT|0.7|Flight arrives at destination|YES'],'paths':['Person|Transport|Passenger to flight through booking|MAKES,INCLUDES_FLIGHT','Record|Location|Booking to destination via flight|INCLUDES_FLIGHT,ARRIVES_AT']}}
async def create_seed_graph_store():
    store=ExcelStore(config.DATA_DIR/'seed_graph_store.xlsx')
    sg=[]; nodes=[]; rels=[]; paths=[]
    embedding_manager = EmbeddingManager()
    for dom,cfg in DOMAINS.items():
        gid=f'seed_{dom}'
        domain_summary = cfg['domain_summary']
        domain_embedding = await embedding_manager.embed_query(domain_summary)
        sg.append({'seed_graph_id':gid,'domain_name':dom,'description':cfg['desc'],'domain_summary':domain_summary,'domain_embedding':domain_embedding,'status':'ACTIVE','quality_score':0.85,'created_at':now(),'updated_at':now()})
        name_to_id={}
        for i,n in enumerate(cfg['nodes'],1):
            cn,aliases,desc,mand,typ=n.split('|'); nid=f'{gid}_node_{i}'; name_to_id[cn]=nid; nodes.append({'node_id':nid,'seed_graph_id':gid,'canonical_name':cn,'aliases':aliases,'description':desc,'mandatory_flag':mand,'node_type':typ})
        for i,r in enumerate(cfg['rels'],1):
            s,t,rt,rev,dirn,w,desc,allowed=r.split('|'); rels.append({'rel_id':f'{gid}_rel_{i}','seed_graph_id':gid,'source_node_id':name_to_id.get(s,''),'target_node_id':name_to_id.get(t,''),'relationship_type':rt,'reverse_relationship_type':rev,'direction':dirn,'weight':w,'description':desc,'allowed_flag':allowed})
        for i,p in enumerate(cfg['paths'],1):
            st,en,desc,al=p.split('|'); paths.append({'path_id':f'{gid}_path_{i}','seed_graph_id':gid,'start_node_type':st,'end_node_type':en,'path_description':desc,'allowed_relationships':al})
    store.write('seed_graphs', __import__('pandas').DataFrame(sg)); store.write('seed_nodes', __import__('pandas').DataFrame(nodes)); store.write('seed_relationships', __import__('pandas').DataFrame(rels)); store.write('seed_traversal_paths', __import__('pandas').DataFrame(paths))
    return str(config.DATA_DIR/'seed_graph_store.xlsx')
if __name__=='__main__': print(asyncio.run(create_seed_graph_store()))
