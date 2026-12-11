import React,{useEffect,useRef,useState} from 'react'
import {createRoot} from 'react-dom/client'
import {Activity,ArrowUpRight,Clapperboard,Film,FolderOpen,Layers,LoaderCircle,ScanLine,Settings2,Trash2,Upload,X} from 'lucide-react'
import './style.css'
import Spatial from './Spatial'
import {AnswerEvidence,EvidenceTimeline,type Answer} from './AnswerEvidence'

type Frame={id:string,seconds:number,frame_index:number}
type Project={id:string,name:string,status:string,progress:number,duration:number,created:string,frames?:Frame[],error?:string,vision_status:string,vision_progress:number,vision_error?:string,vision_meta?:{frames:number,shots:number,detections:{person:number,ball:number}}}
type Settings={provider:string|null,interval:number}
const stamp=(s:number)=>Math.floor(s/60)+':'+(s%60).toFixed(1).padStart(4,'0')
async function api<T,>(url:string,options?:RequestInit):Promise<T>{
  const r=await fetch('/api/'+url,options)
  if(!r.ok){const e=await r.json().catch(()=>({}));throw Error(typeof e.detail==='string'?e.detail:'Request failed ('+r.status+')')}
  return r.json()
}
function Workspace({id,back}:{id:string,back:()=>void}){
  const [p,setP]=useState<Project>(),[error,setError]=useState(''),[q,setQ]=useState(''),[focused,setFocused]=useState(false),[busy,setBusy]=useState(false)
  const [chat,setChat]=useState<{q:string,a:Answer}[]>([])
  const [overlay,setOverlay]=useState(false),[revision,reload]=useState(0)
  const resume=useRef(0)
  const video=useRef<HTMLVideoElement>(null)
  const base='projects/'+id
  useEffect(()=>{let live=true;let timer:ReturnType<typeof setTimeout>
    async function poll(){try{const item=await api<Project>(base);if(!live)return;setP(item);if(['processing','queued'].includes(item.status)||['processing','queued'].includes(item.vision_status))timer=setTimeout(poll,800)}catch(e){if(live)setError(String(e))}}
    poll();return()=>{live=false;clearTimeout(timer)}
  },[base,revision])
  const seek=(time:number)=>{if(video.current){video.current.currentTime=time;video.current.scrollIntoView({block:'nearest'})}}
  async function ask(e:React.FormEvent){e.preventDefault();if(!q.trim()||busy)return;setBusy(true);setError('')
    try{const a=await api<Answer>(base+'/questions',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({question:q,seconds:focused?video.current?.currentTime:null})});setChat([...chat,{q,a}]);setQ('')}catch(e){setError(String(e))}finally{setBusy(false)}}
  return <><button className="quiet" onClick={back}>← Clip library</button><h1>{p?.name??'Opening footage…'}</h1>{p&&<><video ref={video} controls onLoadedMetadata={()=>{if(video.current)video.current.currentTime=resume.current}} src={'/api/'+base+(overlay?'/annotated':'/video')}/>
  {chat.length>0&&<EvidenceTimeline answer={chat[chat.length-1].a} duration={p.duration} seek={seek}/>}
  <section><h2>Tracking analysis</h2>{p.vision_status==='ready'&&p.vision_meta?<><p>{p.vision_meta.frames} frames · {p.vision_meta.shots} shots · {p.vision_meta.detections.person} person detections · {p.vision_meta.detections.ball} ball detections</p><button className="quiet" onClick={()=>{resume.current=video.current?.currentTime??0;setOverlay(!overlay)}}>{overlay?'Show original':'Show annotated video'}</button> <a download="tracking.jsonl" href={'/api/'+base+'/tracking'}>Download tracking records</a></>:['queued','processing'].includes(p.vision_status)?<p>{p.vision_status} · {p.vision_progress}%</p>:<><p>{p.vision_error??'Tracking has not run for this clip.'}</p><button className="quiet" onClick={async()=>{try{await api(base+'/vision',{method:'POST'});reload(v=>v+1)}catch(e){setError(String(e))}}}>Run tracking</button></>}</section>{p.vision_status==='ready'&&<Spatial base={'/api/'+base} frames={p.frames??[]} video={video}/>}<section><h2><ScanLine/> Frame evidence</h2><p>{p.error??(p.status==='ready'?p.frames?.length+' timestamped frames':p.status+' · '+p.progress+'%')}</p><div className="strip">{p.frames?.map(f=><button onClick={()=>seek(f.seconds)} key={f.id}><img src={'/api/'+base+'/frames/'+f.id} alt={'Frame '+f.frame_index}/>{f.id} · {stamp(f.seconds)}</button>)}</div></section>
  <section><h2><Activity/> Tactical assistant</h2>{chat.map((m,i)=><article key={i}><strong>{m.q}</strong><AnswerEvidence question={m.q} answer={m.a} base={base} seek={seek}/></article>)}<div className="answer-prompts">{["Where was the ball detected?","Which tracks moved?","How wide was Team A?"].map(prompt=><button className="quiet" key={prompt} onClick={()=>setQ(prompt)}>{prompt}</button>)}</div><form onSubmit={ask}><label>Question about this clip<input value={q} maxLength={800} placeholder="How are the visible players positioned?" onChange={e=>setQ(e.target.value)}/></label><label><input type="checkbox" checked={focused} onChange={e=>setFocused(e.target.checked)}/> Focus on the current playback time</label><button className="primary" disabled={busy||!q.trim()||p.status!=='ready'}>{busy?'Reviewing frames…':'Ask question'} <ArrowUpRight size={16}/></button></form></section></>}{error&&<p role="alert">{error}</p>}</>
}
function App(){
  const [rows,setRows]=useState<Project[]>([]),[settings,setSettings]=useState<Settings>(),[id,select]=useState(''),[config,showConfig]=useState(false),[busy,setBusy]=useState(false),[error,setError]=useState(''),[loaded,setLoaded]=useState(false)
  const file=useRef<HTMLInputElement>(null)
  const refresh=()=>api<Project[]>('projects').then(r=>{setRows(r);setLoaded(true)}).catch(e=>setError(String(e)))
  useEffect(()=>{refresh();api<Settings>('settings').then(setSettings).catch(e=>setError(String(e)));const t=setInterval(refresh,4000);return()=>clearInterval(t)},[])
  async function upload(f?:File){if(!f||busy)return;setError('');setBusy(true)
    try{if(f.size>128*1024**2)throw Error('Maximum upload size is 128 MiB.');const p=await api<Project>('projects?name='+encodeURIComponent(f.name),{method:'POST',body:f});await refresh();select(p.id);showConfig(false)}catch(e){setError(String(e))}finally{setBusy(false);if(file.current)file.current.value=''}}
  async function remove(p:Project){if(!confirm('Delete '+p.name+' and its evidence?'))return;try{await api('projects/'+p.id,{method:'DELETE'});await refresh()}catch(e){setError(String(e))}}
  const home=()=>{select('');showConfig(false)}
  return <><header><button className="brand" onClick={home}><span><ScanLine/></span>TactiVision <b>AI</b></button><nav><button className={!config?'active':''} onClick={home}><Layers size={16}/>Workspace</button><button className={config?'active':''} onClick={()=>showConfig(true)}><Settings2 size={16}/>Settings</button></nav></header><main>{error&&<aside role="alert">{error}<button onClick={()=>setError('')} aria-label="Dismiss"><X size={16}/></button></aside>}
  {config?<><h1>Workspace settings</h1><section><h2>Processing configuration</h2><p>Frame interval · {settings?.interval??'Unavailable'} seconds</p><p>Visual assistant · {settings?.provider??'Offline'}</p><p>Edit the server’s .env file and restart the backend to apply changes.</p></section></>:id?<Workspace key={id} id={id} back={home}/>:<>
  <div className="eyebrow"><i/> MATCH ANALYSIS</div><h1>Analysis workspace</h1><p className="intro">Review match footage and explore the evidence behind each sequence.</p>
  <div className="hero" onDragOver={e=>e.preventDefault()} onDrop={e=>{e.preventDefault();upload(e.dataTransfer.files[0])}}><div className="pitch" aria-hidden="true"><div/><i/><b/></div><div className="heroText"><div className="iconbox"><Clapperboard/></div><h2>Start a clip analysis</h2><p>Drop match footage here to build a timestamped frame library.</p><button className="primary" disabled={busy} onClick={()=>file.current?.click()}>{busy?<LoaderCircle size={16}/>:<Upload size={16}/>} {busy?'Uploading footage…':'Upload footage'}</button><small>MP4 or WebM · Up to 128 MiB · Best with 15–30s clips</small></div></div>
  <section className="library"><div className="sectionHead"><h2><FolderOpen/> Clip library</h2><span>{loaded?rows.length:'—'} projects</span></div>{!rows.length?<div className="empty"><Film/><div><strong>{loaded?'No footage yet':'Loading footage…'}</strong><p>Your uploaded clips and processing status appear here.</p></div></div>:rows.map(p=><div className="row" key={p.id}><button onClick={()=>select(p.id)}><Film/><strong>{p.name}</strong><span>{stamp(p.duration)} · frames {p.status} · tracking {p.vision_status}</span><ArrowUpRight size={16}/></button><button disabled={[p.status,p.vision_status].some(s=>['queued','processing'].includes(s))} aria-label={'Delete '+p.name} onClick={()=>remove(p)}><Trash2 size={16}/></button></div>)}</section></>}
  <input hidden type="file" ref={file} accept=".mp4,.webm" onChange={e=>upload(e.target.files?.[0])}/></main></>
}
createRoot(document.getElementById('root')!).render(<App/>)

