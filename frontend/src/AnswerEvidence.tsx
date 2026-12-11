type Moment={frame_index:number,seconds:number}
type Observation=Moment & {id:string,text:string,category:string,start?:Moment|null,shot?:number,fact_id?:string}
export type Answer={observations:Observation[],limitation:string,status:string,model:string|null,rejected_claims:number,intent:string}
const timestamp=(s:number)=>Math.floor(s/60)+':'+(s%60).toFixed(2).padStart(5,'0')
export function EvidenceTimeline({answer,duration,seek}:{answer:Answer,duration:number,seek:(t:number)=>void}){
  const moments=new Map<number,Moment>()
  for(const o of answer.observations){if(o.start)moments.set(o.start.frame_index,o.start);moments.set(o.frame_index,o)}
  if(!moments.size)return null
  return <nav className="answer-timeline" aria-label="Answer references on video timeline">{[...moments.values()].sort((a,b)=>a.seconds-b.seconds).map(m=><button key={m.frame_index} style={{left:Math.min(98,100*m.seconds/duration)+'%'}} onClick={()=>seek(m.seconds)} aria-label={'Seek to '+timestamp(m.seconds)} title={timestamp(m.seconds)}>◆</button>)}</nav>
}

export function AnswerEvidence({question,answer,base,seek}:{question:string,answer:Answer,base:string,seek:(t:number)=>void}){
  function exportReport(){
    const blob=new Blob([JSON.stringify({project:base,question,answer},null,2)],{type:'application/json'})
    const url=URL.createObjectURL(blob),link=document.createElement('a')
    link.href=url;link.download='tactivision-evidence-report.json';link.click()
    setTimeout(()=>URL.revokeObjectURL(url),1000)
  }
  return <><p>{answer.status==='insufficient_evidence'?'Insufficient evidence':answer.status==='visual_review'?'Model interpretation · unverified':answer.model?'Model-selected tracking evidence · '+answer.model:'Local tracking evidence'}</p>
    {answer.observations.map((o,i)=><div className="answer-observation" key={o.fact_id??i}><small>{o.category}{o.shot?' · Shot '+o.shot:''}</small><p>{o.text}</p><div className="answer-frames">{(o.start?[o.start,o]:[o]).map(m=><button key={m.frame_index} onClick={()=>seek(m.seconds)} aria-label={'Play moment '+timestamp(m.seconds)}><img src={'/api/'+base+'/evidence-frames/'+m.frame_index} alt={'Source frame '+m.frame_index}/><span>{timestamp(m.seconds)} ↗</span></button>)}</div></div>)}
    <p>{answer.limitation}</p>{answer.rejected_claims>0&&<p>{answer.rejected_claims} proposed claims failed evidence validation.</p>}<button className="quiet" onClick={exportReport}>Export evidence report</button></>
}

