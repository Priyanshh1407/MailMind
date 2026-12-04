import { test, expect } from '@playwright/test';

async function setup(page) {
  const state = { paired: true, connected: true, generation: 1, revision: 0, feedbackCalls: 0, feedbackError: 0, feedbackDelay: 0, emailsDelay: 0, emailsStarted: false, telemetryError: 0, actionError: 0, tokenError: 0, syncCalls: 0, fetchCalls: 0 };
  const stamp = '2026-09-18T12:00:00Z';
  state.rows = Array.from({length:24},(_,index)=>({ id:'synthetic-'+index, account_id:'interview@example.test', sender:'Synthetic Sender <sender@example.test>', subject:'Synthetic email '+index,
    created_at:stamp, body_snippet:'Only synthetic email text is used.', prediction:index===3?null:['IMPORTANT','UPDATES','SPAM'][index%3], local_prediction:'SPAM',
    effective_category:index===3?null:['IMPORTANT','UPDATES','SPAM'][index%3], human_label:null, feedback:null,
    review_reason:index===3?{code:'provider_timeout',message:'The classification provider took too long to respond.'}:null,
    latest_prediction:{category:index===3?null:['IMPORTANT','UPDATES','SPAM'][index%3],outcome:index===3?'UNAVAILABLE':'CLASSIFIED',source:'synthetic',local:{outcome:'ABSTAIN',category:null,model_version:'legacy-binary'}},
    processing:{status:index===3?'retry':'complete',stage:index===3?'classify':'complete',attempt_count:1,next_retry_at:1789750000,error_code:index===3?'provider_transient':null},notification:index===0?{status:'sent'}:null,
    analysis:{analysis_version:'analysis-v1',predicted_category:index===3?null:['IMPORTANT','UPDATES','SPAM'][index%3],explanation_summary:index===3?'The provider timed out, so this message needs review.':'The message contains a direct request with a deadline.',signals:index===3?[]:[{signal:'direct_request',evidence:'Please review the synthetic request.'},{signal:'deadline'}],source:index===3?'system':'local_heuristic',model_version:index===3?null:'synthetic-local-v1',retrieval_used:false},
  }));
  state.rows[0].body=['Hello,','','Please review the synthetic request. It is due on Friday.','','Thanks,','Synthetic Sender'].join(String.fromCharCode(10));
  // Email 0 carries the full decision story; the others use the older layout.
  // Email 1 is a scam check example; risk is shown only when the status says it is on.
  state.rows[1].risk={score:88,band:'high',evidence_level:'full',risk_version:'risk-v1',reviewed_at:null,computed_at:stamp,findings:[{signal:'lookalike_sender',evidence:'sbi-kyc.in',detail:'Resembles sbi.co.in',weight:0.93},{signal:'link_text_mismatch',evidence:'"onlinesbi.sbi" opens bit.ly',weight:0.4}]};
  state.rows[2].risk={score:3,band:'low',evidence_level:'content_only',risk_version:'risk-v1',reviewed_at:null,computed_at:stamp,findings:[]};
  state.rows[0].decision={decided_by:'model',category:'IMPORTANT',route:'fallback',provider:'gemini',model_version:'gemini-3.5-flash-lite',precedents:{used:3,lookup:'used'},second_opinion:{category:'SPAM',agrees:false},elapsed_ms:1201,your_label:null};
  state.actions=[{action_id:7,account_id:'interview@example.test',email_id:'synthetic-0',fingerprint:'a'.repeat(64),action_type:'reply_required',title:'Reply to synthetic sender',description:'Send the requested confirmation.',evidence:'Please review the synthetic request.',due_at:'2026-10-02T11:30:00.000000Z',due_precision:'exact_time',confidence:'high',extraction_source:'local_heuristic',status:'open',snoozed_until:null,revision:0,created_at:stamp,updated_at:stamp,completed_at:null,analysis_revision:stamp,next_reminder_at:null,delivered_reminder_count:0}];
  await page.route('**/*',async route=>{
    const url=new URL(route.request().url());
    if(url.origin==='http://127.0.0.1:18106')return route.continue();
    if(url.origin!=='http://127.0.0.1:8000')return route.abort(); // Never contact real providers or font hosts.
    let status=200, data;
    const identity={account_id:'interview@example.test',generation:state.generation};
    const method=route.request().method(), path=url.pathname;
    if(path==='/session' && method==='POST'){state.paired=true;data={csrf_token:'synthetic-csrf'};}
    else if(!state.paired){status=401;data={detail:'Sign in to this local app first.'};}
    else if(path==='/session')data={email:identity.account_id,csrf_token:'synthetic-csrf',connected:state.connected,purge_pending:false,generation:state.generation,read_only:!state.connected&&state.workerError==='gmail_unavailable'};
    else if(path==='/status')data={...identity,connected:state.connected,is_polling:false,auth_in_progress:false,purge_pending:false,auto_mark_read:false,ingestion_paused:true,fetch_next_available:true,live_monitoring:true,active_pending_tasks:1,live_pending_tasks:0,backlog_pending_tasks:1,max_pending_tasks:100,resume_pending_tasks:50,current_batch_target_tasks:100,current_batch_admitted_tasks:100,workflow_total_tasks:24,workflow_finished_tasks:23,processing_counts:{complete:23,retry:1},notification_counts:{sent:1},ingestion_failures:[],semantic_search_index:{pending:0,indexed:24,failed:0},intelligence_backfill:{enabled:true,eligible:2,queued:0,running:0,retry:0,complete:0,dead:0},signals:state.signals||{captured:20,eligible:4,queued:0,running:0,retry:0,complete:0,dead:0},risk:{enabled:true,high:1,medium:0,low:1,high_unreviewed:state.riskReviewed?0:1,unscored:22},ledger:{enabled:state.ledgerEnabled!==false},questions:{enabled:true},follow_ups:{enabled:true},brief:{enabled:true},ai:state.ai||{state:'ok',reason:null,waiting:0,retry_in_seconds:null},poll_interval_seconds:60,worker_lease_seconds:90,worker:state.workerError?{heartbeat_at:stamp,last_success_at:stamp,last_error_at:stamp,last_error_code:state.workerError}:null,connectivity:state.workerError?{gmail:'unreachable',failed_checks:3,retry_in_seconds:20}:{gmail:'ok',failed_checks:0,retry_in_seconds:null},ingestion:{status:'deferred',fetched_count:100,failed_count:0,last_checked_at:stamp,has_more:1,backlog_authorized:0,live_status:'empty',last_live_sync_at:stamp}};
    else if(path==='/telemetry'){
      status=state.telemetryError||200;
      data=status!==200?{detail:'Synthetic telemetry outage.'}:{...identity,totals:{saved:24,completed:23,labelled:state.rows.filter(row=>row.human_label).length,corrected:state.rows.filter(row=>row.human_label&&row.human_label!==row.prediction).length,confirmed:state.rows.filter(row=>row.human_label&&row.human_label===row.prediction).length,feedback_events:state.revision,prediction_attempts:24},classification_timing:{mean_ms:1201,sample_count:24},local_model:{ready:state.localReady||false,version:'legacy-binary',evaluation_scope:state.evaluationScope||null},mode:{local_only:state.localOnly||false},providers:{gemini:state.localOnly?'disabled_local_only':'configured_unverified',groq:state.localOnly?'disabled_local_only':'unconfigured'}};
    } else if(path==='/emails'){
      state.emailsStarted=true;
      const search=url.searchParams.get('search')||'',category=url.searchParams.get('category'),emailId=url.searchParams.get('email_id');
      const rows=state.rows.filter(row=>(!emailId||row.id===emailId)&&(row.subject+' '+row.sender+' '+row.body_snippet).toLowerCase().includes(search.toLowerCase())&&(!category||(row.effective_category||'NEEDS_REVIEW')===category));
      const offset=Number(url.searchParams.get('offset')||0),limit=Number(url.searchParams.get('limit')||20);
      data={...identity,emails:JSON.parse(JSON.stringify(rows.slice(offset,offset+limit))),total:rows.length,limit,offset,has_more:offset+limit<rows.length,search_mode:search.length>=3?'hybrid':'text',semantic_available:true,semantic_index:{pending:0,indexed:rows.length,failed:0}};
      if(state.emailsDelay)await new Promise(resolve=>setTimeout(resolve,state.emailsDelay));
      // A test can hold one specific search open until it releases the gate.
      if(state.holdSearch&&search===state.holdSearch){state.heldSearchStarted=true;await state.searchGate;}
    } else if(path==='/actions/summary'){
      status=state.actionError||200;
      const counts={open:0,completed:0,dismissed:0,snoozed:0};
      state.actions.forEach(action=>counts[action.status]++);
      const typeCounts={};state.actions.forEach(action=>typeCounts[action.action_type]=(typeCounts[action.action_type]||0)+1);
      data=status!==200?{detail:'Synthetic Action Center outage.'}:{...identity,total:state.actions.length,overdue:0,due_soon:counts.open,status_counts:counts,type_counts:typeCounts,reminder_counts:{scheduled:0,claimed:0,delivered:0,dismissed:0,retry:0,dead:0}};
    } else if(path==='/actions'){
      status=state.actionError||200;
      const actionStatus=url.searchParams.get('status');
      const actionType=url.searchParams.get('action_type');
      const actions=state.actions.filter(action=>(!actionStatus||action.status===actionStatus)&&(!actionType||action.action_type===actionType));
      data=status!==200?{detail:'Synthetic Action Center outage.'}:{...identity,actions:JSON.parse(JSON.stringify(actions)),limit:Number(url.searchParams.get('limit')||50),offset:Number(url.searchParams.get('offset')||0)};
    } else if(path.startsWith('/actions/')&&(method==='PATCH'||path.endsWith('/snooze'))){
      const actionId=Number(path.split('/')[2]),action=state.actions.find(item=>item.action_id===actionId),body=route.request().postDataJSON();
      action.status=path.endsWith('/snooze')?'snoozed':body.status;
      action.snoozed_until=path.endsWith('/snooze')?body.snoozed_until:null;
      action.completed_at=action.status==='completed'?'2026-09-28T10:00:00.000000Z':null;
      action.updated_at='2026-09-28T10:00:00.000000Z';
      action.revision++;
      data=JSON.parse(JSON.stringify(action));
    } else if(path==='/analytics/tokens'){
      status=state.tokenError||200;
      const window=url.searchParams.get('window')||'day';
      data=status!==200?{detail:'Synthetic token analytics outage.'}:{...identity,window,timezone:'Asia/Kolkata',start_at:'2026-09-27T18:30:00.000000Z',end_at:'2026-09-28T18:30:00.000000Z',totals:{event_count:2,input_tokens:120,output_tokens:30,total_tokens:150,unknown_events:0},provider_billed_tokens:130,local_processed_tokens:20,providers:[{key:'gemini',event_count:1,input_tokens:100,output_tokens:30,total_tokens:130,unknown_events:0},{key:'local',event_count:1,input_tokens:20,output_tokens:0,total_tokens:20,unknown_events:0}],operations:[{key:'classification_analysis',event_count:2,input_tokens:120,output_tokens:30,total_tokens:150,unknown_events:0}],count_methods:[{key:'provider_reported',event_count:2,input_tokens:120,output_tokens:30,total_tokens:150,unknown_events:0}],outcomes:[{key:'success',event_count:2,input_tokens:120,output_tokens:30,total_tokens:150,unknown_events:0}],daily:[{date:'2026-09-28',start_at:'2026-09-27T18:30:00.000000Z',end_at:'2026-09-28T18:30:00.000000Z',event_count:2,input_tokens:120,output_tokens:30,total_tokens:150,unknown_events:0,provider_billed_tokens:130,local_processed_tokens:20}]};
    } else if(path==='/feedback'){
      state.feedbackCalls++;
      if(state.feedbackDelay)await new Promise(resolve=>setTimeout(resolve,state.feedbackDelay));
      if(state.feedbackError){status=state.feedbackError;data={detail:'Synthetic feedback save failed.'};}
      else{const body=route.request().postDataJSON(),row=state.rows.find(row=>row.id===body.email_id);row.human_label=body.label;row.effective_category=body.label;row.feedback={revision_id:++state.revision,label:body.label,indexing_state:'pending'};data={revision_id:state.revision,indexing_state:'pending',message:'Correction saved. Indexing will retry.'};status=202;}
    } else if(path.startsWith('/feedback/')&&method==='DELETE'){
      const row=state.rows.find(row=>row.id===decodeURIComponent(path.split('/')[2]));row.human_label=null;row.effective_category=row.prediction;row.feedback={revision_id:++state.revision,label:null,indexing_state:'pending'};data={revision_id:state.revision,indexing_state:'pending',message:'Feedback removed. Previous feedback history is kept. Index cleanup is queued.'};
    } else if(path.endsWith('/history'))data={...identity,feedback:[{revision_id:1,label:'UPDATES',indexing_state:'indexed',created_at:stamp}],processing:[{stage:'notify',outcome:'sent',created_at:stamp}]};
    else if(path==='/logout'){state.paired=false;state.connected=false;state.generation++;data={message:'Signed out. Saved mail is kept.'};}
    else if(path==='/inbox/sync'){state.syncCalls++;status=202;data={job_id:43,status:'queued',message:'Checking Gmail for new messages.'};}
    else if(path==='/ingestion/fetch-next'){state.fetchCalls++;(state.fetchBodies||=[]).push(route.request().postDataJSON());status=202;data={job_id:44,status:'queued',message:'Loading the next 20 older messages.'};}
    else if(path==='/briefs/today'){state.brief||={brief_id:4,brief_date:'2026-09-18',status:'ready',brief:{mode:'agents',sections:[{title:'Needs you today',sentences:[{text:'Review the synthetic request by Friday.',citations:[{email_id:'synthetic-0',quote:'It is due on Friday',subject:'Synthetic email 0'}]}]}],proposals:[{type:'complete_action',ref:'action:7',label:'Mark the synthetic reply done',action_id:7,email_id:'synthetic-0',message_id:null,state:'proposed'},{type:'draft_follow_up',ref:'waiting:sent-1',label:'Follow up with Priya',action_id:null,email_id:null,message_id:'sent-1',state:'proposed'}],dropped_sentences:0,counts:{}},trace:[{agent:'triage',candidates:6,chosen:2,elapsed_ms:900},{agent:'research',ref_kind:'action',facts:1,elapsed_ms:800},{agent:'writer',sentences:1,dropped:0,elapsed_ms:1000}],total_tokens:3100,latency_ms:2700,error_code:null,created_at:stamp,updated_at:stamp};data={...identity,scheduled_time:'08:30',brief:state.brief};}
    else if(path.startsWith('/briefs/4/proposals/')){const [, , , , index, decision]=path.split('/');(state.decisions||=[]).push(index+':'+decision);state.brief.brief.proposals[Number(index)].state=decision==='approve'?'approved':'dismissed';data={brief_id:4,index:Number(index),state:state.brief.brief.proposals[Number(index)].state,...(state.brief.brief.proposals[Number(index)].type==='draft_follow_up'?{open:'follow-ups',message_id:'sent-1'}:{}),message:'Done.'};}
    else if(path==='/follow-ups/sent'){data={...identity,messages:[{message_id:'sent-1',thread_id:'thread-1',to:'Priya Menon <priya@zoho.example>',subject:'Application for Backend Engineer',snippet:'I applied for the Backend Engineer role on 12 September.',sent_at:1789000000000,reply_state:'waiting',waiting_days:4}],total:1,limit:25,offset:0,refreshing:false,refreshed_at:stamp,has_more:false,error_code:null};}
    else if(path==='/follow-ups/sent/refresh'){state.sentRefreshes=(state.sentRefreshes||0)+1;status=202;data={status:'running',message:'Fetching your sent mail...'};}
    else if(path==='/follow-ups/drafts'&&method==='POST'){state.draftRequest=route.request().postDataJSON();state.draftPolls=0;status=202;data={follow_up_id:3,status:'running',message:'Reading the thread...'};}
    else if(path==='/follow-ups/drafts/3'&&method==='GET'){state.draftPolls++;const done=state.draftPolls>1;data={...identity,follow_up_id:3,message_id:'sent-1',thread_id:'thread-1',length:'standard',status:done?'drafted':'running',text:done?'Dear Ms. Menon,\n\nI am writing about my application for the Backend Engineer role, which I submitted on 12 September. Could you let me know whether it has been shortlisted?\n\nRegards,\nArjun Nair':null,issues:[],revised:true,summary:[{from:'You',date:'12 Sep 2026',preview:'I applied for the Backend Engineer role.'}],references:['Backend Engineer role'],recipient:'Priya Menon',total_tokens:done?900:null,latency_ms:done?3100:null,error_code:null,created_at:stamp,updated_at:stamp};}
    else if(path==='/follow-ups/drafts/3'&&method==='PATCH'){state.draftMarked=route.request().postDataJSON();data={follow_up_id:3,status:'copied',message:'Saved.'};}
    else if(path==='/questions'&&method==='POST'){state.asked=route.request().postDataJSON();state.askPolls=0;status=202;data={question_id:9,status:'running',message:'Searching your saved mail...'};}
    else if(path==='/questions/9'){state.askPolls++;const done=state.askPolls>1;data={...identity,question_id:9,question:state.asked.question,status:done?'answered':'running',answer:done?{sentences:[{text:'Please review the synthetic request by Friday.',citations:[{email_id:'synthetic-0',quote:'It is due on Friday',subject:'Synthetic email 0',date:'2026-09-18'}]}],unanswerable:false,dropped_sentences:1,citations_total:2,citations_verified:1}:null,trace:done?[{step:1,action:'search_mail',query:'synthetic request',results:3,elapsed_ms:900},{step:2,action:'read_email',email_id:'synthetic-0',ok:true,elapsed_ms:800},{step:3,action:'final',elapsed_ms:1100}]:[{step:1,action:'search_mail',query:'synthetic request',results:3,elapsed_ms:900}],total_tokens:done?2400:null,latency_ms:done?2800:null,error_code:null,created_at:stamp,updated_at:stamp};}
    else if(path==='/questions'){data={...identity,questions:[]};}
    else if(path==='/ledger/summary'){const month=url.searchParams.get('month')||'2026-09';state.ledgerMonths=[...(state.ledgerMonths||[]),month];const spent=state.ledgerSpent??152400;data={...identity,month,currency:'INR',totals:{INR:{spent_minor:spent,refunds_minor:49900,bills_minor:99900,count:5,net_minor:spent-49900}},trend:Array.from({length:12},(_,i)=>({month:'2026-'+String(i+1).padStart(2,'0'),spent_minor:i*10000,refunds_minor:0})),category_trend:Array.from({length:12},(_,i)=>({month:'2026-'+String(i+1).padStart(2,'0'),categories:i?{food_delivery:i*6000,entertainment:i*4000}:{}})),top_categories:['food_delivery','entertainment'],today:'2026-11-20',daily:Array.from({length:30},(_,i)=>({day:month+'-'+String(i+1).padStart(2,'0'),count:[3,9,17].includes(i)?1:0,spent_minor:i===3?26500:i===9?64900:i===17?61000:0})),festival_days:[{name:'Ganesh Chaturthi',from:'2026-09-08',to:'2026-09-16'}],merchants:[{merchant:'Swiggy',currency:'INR',count:3,spent_minor:87600},{merchant:'Netflix',currency:'INR',count:1,spent_minor:64900}],by_method:[{method:'upi',count:3,spent_minor:87600},{method:'card',count:1,spent_minor:64900}],cards:{count:1,spent_minor:64900,statements:[{email_id:'synthetic-statement',issuer:'Synthetic Card',amount_minor:845000,currency:'INR',day:'2026-09-20',evidence:'Total Amount Due: Rs. 8,450.00'},{email_id:'synthetic-statement-old',issuer:'Synthetic Card',amount_minor:520000,currency:'INR',day:'2026-09-10',evidence:'Total Amount Due: Rs. 5,200.00'}],bill_payments:1,card_bill_rows:3,bills:[{email_id:'synthetic-statement',issuer:'Synthetic Card',currency:'INR',statement_day:'2026-11-10',due_on:'2026-11-28',total_minor:845000,minimum_minor:43000,status:'due',days_left:8,paid_minor:null,paid_on:null,paid_email_id:null},{email_id:'synthetic-statement-old',issuer:'Synthetic Card',currency:'INR',statement_day:'2026-10-10',due_on:'2026-10-28',total_minor:520000,minimum_minor:26000,status:'paid',days_left:-23,paid_minor:520000,paid_on:'2026-10-25',paid_email_id:'synthetic-pay'}],next_due:{email_id:'synthetic-statement',issuer:'Synthetic Card',currency:'INR',statement_day:'2026-11-10',due_on:'2026-11-28',total_minor:845000,minimum_minor:43000,status:'due',days_left:8,paid_minor:null,paid_on:null,paid_email_id:null}},scan:{done:6,not_transaction:18,retry:0,waiting:0},needs_check:2,needs_check_payments:1,categories:[{key:'food_delivery',label:'Food delivery',group:'Everyday'},{key:'groceries',label:'Groceries',group:'Everyday'},{key:'entertainment',label:'Entertainment and subscriptions',group:'Lifestyle'},{key:'uncategorised',label:'Not categorised yet',group:'Other'}],by_category:[{category:state.swiggyCategory||'food_delivery',label:state.swiggyCategory==='groceries'?'Groceries':'Food delivery',spent_minor:87600,refunds_minor:0,net_minor:87600,count:3},{category:'entertainment',label:'Entertainment and subscriptions',spent_minor:spent-87600,refunds_minor:49900,net_minor:spent-87600-49900,count:1}],invested:{amount_minor:400000,count:4,unstated:0,incomplete:Boolean(state.investmentsIncomplete),problems:0,needs_check:0},calculation:{currency:'INR',spent:{count:4,amount_minor:spent},refunds:{count:1,amount_minor:49900},not_counted:[{reason:'duplicate',label:'Duplicate copy',explanation:'Another email for the same payment is already counted.',count:1,amount_minor:26500,needs_check:false},{reason:'possible_duplicate',label:'Needs your check: possible duplicate',explanation:'Same merchant and amount within 2 days.',count:1,amount_minor:47000,needs_check:true},{reason:'investment',label:'Investment',explanation:'Money moved into an investment.',count:1,amount_minor:100000,needs_check:false}]}};}
    else if(path==='/ledger/entries'&&method==='GET'){state.ledgerEntry||={entry_id:5,email_id:'synthetic-0',kind:'purchase',amount_minor:26500,currency:'INR',merchant:'Swiggy',occurred_at:stamp,renews_on:null,period:null,evidence:'Order total: Rs 265',source:'gemini',revision:0,user_corrected:false,merchant_display:'Swiggy',status:'counted',reason:'spent',reason_label:'Counted as spent',reason_text:'Money that left your account.',related_to:null,decision:null,merchant_key:'swiggy',category:'food_delivery',category_label:'Food delivery',category_reason:'The merchant name contains "swiggy".',category_source:'directory'};state.ledgerQueries=[...(state.ledgerQueries||[]),url.search];state.ledgerStatuses=[...(state.ledgerStatuses||[]),url.searchParams.get('status')||'all'];const wanted=url.searchParams.get('status');const rows=[state.ledgerEntry].filter(row=>!wanted||wanted==='all'||row.status===wanted);data={...identity,entries:rows,total:rows.length,limit:50,offset:0,status:wanted||'all'};}
    else if(path.startsWith('/ledger/entries/')&&method==='PATCH'){const body=route.request().postDataJSON();state.ledgerPatch=body;state.ledgerEntry={...state.ledgerEntry,...body,expected_revision:undefined,revision:state.ledgerEntry.revision+1,user_corrected:true};delete state.ledgerEntry.expected_revision;state.ledgerSpent=152400-26500+body.amount_minor;data={...identity,entry:state.ledgerEntry,message:'Saved. Your correction is kept.'};}
    else if(path==='/ledger/decisions'&&method==='PUT'){const body=route.request().postDataJSON();state.ledgerDecisions=[...(state.ledgerDecisions||[]),body];if(body.target==='entry'){const excluded=body.decision==='exclude';state.ledgerEntry={...state.ledgerEntry,decision:body.decision,status:excluded?'not_counted':'counted',reason:excluded?'excluded_by_you':'spent',reason_label:excluded?'Excluded by you':'Counted as spent'};state.ledgerSpent=excluded?152400-26500:152400;}else state.netflixDecision=body.decision;data={...identity,...body,message:body.decision===null?'Undone. Totals recalculated.':'Saved. Totals recalculated.'};}
    else if(path==='/ledger/categories'&&method==='PUT'){const body=route.request().postDataJSON();state.categoryChoices=[...(state.categoryChoices||[]),body];state.swiggyCategory=body.category;state.ledgerEntry={...state.ledgerEntry,category:body.category||'food_delivery',category_label:body.category==='groceries'?'Groceries':'Food delivery',category_source:body.category?'you':'directory',category_reason:body.category?'You put every payment from Swiggy in Groceries.':'The merchant name contains "swiggy".'};data={...identity,...body,message:'Saved. Every payment from this merchant is in this category now.'};}
    else if(path==='/ledger/reminders'){data={...identity,disclaimer:'Calculated from your previous spending habits in your saved mail. Your actual spending may differ; this is not financial advice.',reminders:state.reminderDismissed?[]:[{reminder_key:'festival:christmas_new_year:2026-12-25:8w',kind:'festival',title:'Christmas and New Year is about 5 weeks away',body:'Christmas and New Year is approaching (festival spending usually starts around 15 Dec 2026). It may bring some extra expenses this month, so check your budget and be ready.',event_day:'2026-12-25',created_at:stamp}]};}
    else if(path.startsWith('/ledger/reminders/')&&method==='POST'){state.reminderDismissed=decodeURIComponent(path.split('/')[3]);data={...identity,key:state.reminderDismissed,message:'Reminder dismissed.'};}
    else if(path==='/ledger/plan'){const tip={amount_minor:900000,weeks:46,weekly_minor:19566,covers_minor:900036,basis:'extra over usual'};data={...identity,today:'2026-11-20',first_mail:'2026-07-28',festival_dates_checked_on:'2026-11-20',festival_dates_missing:state.datesMissing?[{name:'Diwali',known_until:2030}]:[],disclaimer:'Calculated from your previous spending habits in your saved mail. Your actual spending may differ; this is not financial advice.',festivals:[...(state.festivalSoon?[{key:'christmas_new_year',name:'Christmas and New Year',day:'2026-12-08',days_away:18,moon:false,ongoing:false,window:{from:'2026-12-01',to:'2026-12-15'},suggestion:{amount_minor:300000,weeks:2,weekly_minor:150000,covers_minor:300000,basis:'extra over usual'},why_none:null,last:null}]:[]),...(state.festivalOnNow?[{key:'christmas_new_year',name:'Christmas and New Year',day:'2026-12-25',days_away:35,moon:false,ongoing:true,window:{from:'2026-11-15',to:'2027-01-01'},suggestion:null,why_none:'Christmas and New Year is on now.',last:null}]:[]),{key:'diwali',name:'Diwali',day:'2027-10-29',days_away:343,moon:false,window:{from:'2027-10-10',to:'2027-10-31'},suggestion:tip,why_none:null,last:{day:'2026-11-08',from:'2026-10-22',to:'2026-11-10',days:20,total_minor:1100000,count:2,usual:{from:'2026-07-24',to:'2026-10-21',days:80,total_minor:800000,per_day_minor:10000,for_window_minor:200000},by_category:[{category:'Shopping (clothes, electronics)',amount_minor:1100000}],payments:[{entry_id:71,email_id:'synthetic-7',merchant:'Jeweller',category:'Shopping (clothes, electronics)',occurred_at:'2026-11-01T08:00:00.000000Z',amount_minor:900000},{entry_id:72,email_id:'synthetic-8',merchant:'Sweets',category:'Food and dining',occurred_at:'2026-11-07T08:00:00.000000Z',amount_minor:200000}]}},{key:'holi',name:'Holi',day:'2027-03-23',days_away:123,moon:false,window:{from:'2027-03-17',to:'2027-03-24'},suggestion:null,why_none:"Your saved mail starts on 2026-07-28, after last year's Holi window began (2026-02-26), so there is nothing to base a suggestion on. Nothing is estimated.",last:{day:'2026-03-04',from:'2026-02-26',to:'2026-03-05',days:8}}],trips:{upcoming:[{provider:'irctc',day:'2026-12-12',days_away:22,subject:'Booking Confirmed',email_id:'synthetic-9',emails:2,booking_paid_minor:250000,suggestion:null,why_none:'No past trip in your saved mail to compare with, so no amount is suggested.'}],past:[],average_minor:null,trip_days:7},card_bills:[{email_id:'synthetic-statement',issuer:'Synthetic Card',currency:'INR',statement_day:'2026-11-10',due_on:'2026-11-28',total_minor:845000,minimum_minor:43000,status:'due',days_left:8,paid_minor:null,paid_on:null,paid_email_id:null},{email_id:'synthetic-statement-old',issuer:'Synthetic Card',currency:'INR',statement_day:'2026-10-10',due_on:'2026-10-28',total_minor:520000,minimum_minor:26000,status:'paid',days_left:-23,paid_minor:520000,paid_on:'2026-10-25',paid_email_id:'synthetic-pay'}],upcoming:{days:30,total_minor:364900,items:[{kind:'renewal',name:'Netflix',day:'2026-12-05',amount_minor:64900,certainty:'at its last charged price',email_id:'synthetic-2'},{kind:'sip',name:'SIP debit (expected)',day:'2026-12-16',amount_minor:300000,certainty:'expected: your last two months were each this amount on about this day',email_id:null}]}};}
    else if(path==='/ledger/review'){data={...identity,entries:[{...(state.ledgerEntry||{}),entry_id:9,email_id:'synthetic-9',bank:'HDFC Bank',method:'upi',account_hint:'4821',sender_verified:1,merchant:'Spice Garden',merchant_display:'Spice Garden',merchant_key:'spice garden',status:'needs_check',reason:'from_you',reason_label:'Needs your check: sent by you',reason_text:'This email came from your own address.',kind:'purchase',amount_minor:47000,currency:'INR',occurred_at:stamp,renews_on:null,period:null,evidence:'Order total: Rs 470',source:'local',revision:0,user_corrected:false,related_to:null,decision:null,category:'uncategorised',category_label:'Not categorised yet',category_reason:'No rule matches this merchant yet.',category_source:'none'}],investments:[{kind:'unrecognised',fund:null,trade_date:null,amount_minor:null,email_id:'inv-odd',why:'An investment transaction confirmation in a layout MailMind cannot read yet.'}],total:2};}
    else if(path==='/ledger/teach'&&method==='GET'){data={...identity,items:state.teachDone?[]:[{payee_key:'bluecanvas studio',name:'Bluecanvas Studio',count:2,totals:{INR:120000},addresses:['bluecanvas.studio@okicici'],banks:['HDFC Bank'],email_ids:['synthetic-1']}],total:state.teachDone?0:1};}
    else if(path==='/ledger/teach'&&method==='PUT'){const body=route.request().postDataJSON();state.teachAnswers=[...(state.teachAnswers||[]),body];state.teachDone=true;if(body.action==='answer')state.rules=[{payee_key:body.payee_key,name:body.name,kind:body.kind,kind_label:'Spending',category:body.category??null,category_label:body.category==='groceries'?'Groceries':null,aliases:[],addresses:['bluecanvas.studio@okicici'],payments:2,updated_at:stamp}];data={...identity,payee_key:body.payee_key,action:body.action,message:body.action==='skip'?'Skipped. MailMind will not ask about this payee again.':'Saved. Every past and future payment to this payee follows your answer.'};}
    else if(path==='/ledger/rules'&&method==='GET'){data={...identity,rules:state.rules||[],total:(state.rules||[]).length};}
    else if(path.startsWith('/ledger/rules/')&&method==='DELETE'){state.ruleDeletes=[...(state.ruleDeletes||[]),decodeURIComponent(path.slice('/ledger/rules/'.length))];state.rules=[];data={...identity,payee_key:'x',message:'Undone. Payments to this payee follow the built-in rules again.'};}
    else if(path==='/ledger/investments'){const month=url.searchParams.get('month')||'2026-09';const line=(fund,amount,ref,proofs)=>({fund,scheme:fund+' Fund - Gr',folio:'1000001',trade_date:'2026-09-05',amount_minor:amount,source:'distributor',reference:ref,counted:true,check:'printed total',units:null,nav:null,proofs:[{email_id:'nj-1',source:'distributor',evidence:'1 '+ref+' '+amount/100+'(A)'},...(proofs?[{email_id:'cams-'+ref,source:'registrar',evidence:'for Rs. '+(amount/100-0.04)}]:[])]});data={...identity,month,invested_minor:400000,count:4,unstated:0,unstated_emails:0,unverified:0,orders:1,unrecognised:[],in_spam:state.investmentInSpam?[{email_id:'inv-spam',received_at:stamp,description:'an investment transaction confirmation from a mutual fund registrar'}]:[],net_of_stamp_duty:false,funds:[{fund:'Alpha',count:2,amount_minor:300000},{fund:'Beta',count:2,amount_minor:100000}],installments:[line('Alpha',250000,'5100000001',true),line('Alpha',50000,'5100000002',true),line('Beta',50000,'5100000003',false),line('Beta',50000,'5100000004',false)],schedule:{debit_on:'2026-09-04',amount_minor:400000,installments:4,funds:['Alpha','Beta'],email_id:'nj-notice',evidence:'Total Debit Amount 4000',upcoming:false},incomplete:state.investmentsIncomplete?{found:4,usual:6,usual_month:'2026-10',missing_funds:['Gamma']}:null,problems:[],plan:null,by_folio:[{fund:'Alpha',folio:'1000001',scheme:'Alpha Fund - Gr',count:2,amount_minor:300000},{fund:'Beta',folio:'1000001',scheme:'Beta Fund - Gr',count:2,amount_minor:100000}],trend:Array.from({length:12},(_,i)=>({month:'2026-'+String(i+1).padStart(2,'0'),invested_minor:i>7?400000:0,funds:i>7?{Alpha:300000,Beta:100000}:{}}))};}
    else if(path==='/ledger/subscriptions'){const cancelled=state.netflixDecision==='cancelled';const sub=(merchant,key,amount,status,email)=>({key,merchant,currency:'INR',period:'monthly',amount_minor:amount,monthly_minor:amount,counted_monthly_minor:status==='active'?amount:0,last_charged_at:stamp,renews_on:state.renewSoon||'2099-10-05',spending_category:'Entertainment and subscriptions',charges:3,category:'streaming',email_id:email,evidence:'Rs '+amount/100+' charged',basis:'stated',status,status_reason:status==='active'?'Charged recently.':'You marked it cancelled.',decision:status==='active'?null:'cancelled',cancel_email_id:null,cancel_evidence:null,history:[{entry_id:31,email_id:email,occurred_at:'2026-08-05T08:00:00.000000Z',amount_minor:amount-1000},{entry_id:32,email_id:email,occurred_at:'2026-09-05T08:00:00.000000Z',amount_minor:amount}]});const netflix=sub('Netflix','netflix|INR',64900,cancelled?'cancelled':'active','synthetic-2');const spotify=sub('Spotify','spotify|INR',11900,'active','synthetic-4');const active=[netflix,spotify].filter(item=>item.status==='active');data={...identity,subscriptions:[...active,...[netflix].filter(item=>item.status!=='active')],totals:[{currency:'INR',monthly_minor:active.reduce((sum,item)=>sum+item.monthly_minor,0),count:active.length}],insights:active.length>1?[{kind:'overlap',category:'streaming',currency:'INR',merchants:active.map(item=>item.merchant),monthly_minor:76800}]:[]};}
    else if(path.endsWith('/risk/review')){state.riskReviewed=true;state.rows[1].risk.reviewed_at='2026-09-28T10:00:00.000000Z';data={email_id:'synthetic-1',reviewed_at:'2026-09-28T10:00:00.000000Z',message:'Marked as reviewed.'};}
    else if(path==='/tasks/retry-all'){state.retryAll=(state.retryAll||0)+1;data={tasks:11,downloads:14,message:'11 email(s) and 14 download(s) will be retried.'};}
    else if(path==='/signals/backfill'){(state.signalBodies||=[]).push(route.request().postDataJSON());state.signals={captured:20,eligible:0,queued:4,running:0,retry:0,complete:0,dead:0};status=202;data={job_id:46,status:'queued',admitted:4,eligible:0,message:'Capturing security signals for 4 saved emails. This only re-reads headers and links; nothing else changes.'};}
    else if(path==='/intelligence/backfill'){state.backfillCalls=(state.backfillCalls||0)+1;status=202;data={job_id:45,status:'queued',requested:20,admitted:2,eligible:2,capacity:99,message:'Queued 2 saved emails for analysis.'};}
    else {status=404;data={detail:'Synthetic route not found.'};}
    try{await route.fulfill({status,contentType:'application/json',headers:{'Access-Control-Allow-Origin':'http://127.0.0.1:18106','Access-Control-Allow-Credentials':'true'},body:JSON.stringify(data)});}catch{ /* cancelled route during logout or teardown */ }
  });
  await page.goto('/');
  await expect(page.getByRole('button',{name:'Account options'})).toBeVisible();
  await expect(page.getByRole('article',{name:'Synthetic email 0',exact:true})).toBeVisible();
  return state;
}

test('stats are account totals and readiness is honest',async({page})=>{
  await setup(page);
  await expect(page.getByText('1–20 of 24 matching saved emails').first()).toBeVisible();
  await expect(page.getByRole('heading',{name:'Saved emails',exact:true}).locator('..')).toContainText('24');
  await expect(page.getByText('1.3 s',{exact:true})).toBeVisible(); // 1201 ms, one decimal, rounded up
  await page.getByRole('button',{name:'Systems healthy'}).click();
  await expect(page.getByText('Unavailable for three-category inference',{exact:false})).toBeVisible();
  await expect(page.locator('.health-grid p').filter({hasText:'Gemini:'})).toContainText('Configured');
  await expect(page.getByText('240ms',{exact:true})).toHaveCount(0);
  await expect(page.getByText('2/2',{exact:true})).toHaveCount(0);
});
test('all four lanes show their correct styles and names',async({page})=>{
  await setup(page);
  for(const category of ['Important','Updates','Spam','Needs Review'])await expect(page.getByRole('region',{name:category+' emails',exact:true})).toBeVisible();
  const spam=page.getByRole('article',{name:'Synthetic email 2',exact:true}).locator('.category-badge');
  await expect(spam).toHaveCSS('color','rgb(255, 107, 112)');
  await expect(page.getByRole('article',{name:'Synthetic email 3',exact:true})).toContainText('Needs review: The classification provider took too long to respond.');
  await expect(page.getByText('BLOCKED',{exact:true})).toHaveCount(0);
});
test('Phase 6 tabs, KPIs, action lifecycle and source navigation work together',async({page})=>{
  test.setTimeout(40000);  // a long walk through every tab; 20 s is too tight on a slow machine
  await setup(page);
  // One overview: inbox stats and follow-through KPIs share the same card design.
  const summary=page.getByRole('region',{name:'Overview'});
  // Eight core cards, plus "Risky emails" and "Spent this month" because those features are on.
  await expect(summary.locator('.stat')).toHaveCount(10);
  await expect(summary).toContainText('Risky emails1');
  await expect(summary).toContainText('Open actions1');
  await expect(summary).toContainText('Due soon1');
  await expect(summary).toContainText('Tokens today150');
  await expect(summary).toContainText('Saved emails24');
  // The section tabs live in the header navbar.
  await expect(page.locator('header .header-nav').getByRole('tablist',{name:'Dashboard sections'})).toBeVisible();
  const inbox=page.getByRole('tab',{name:'Inbox'});
  await inbox.focus();
  await page.keyboard.press('ArrowRight');
  await expect(page.getByRole('tab',{name:'Money'})).toBeFocused();  // Money sits right after Inbox
  await page.keyboard.press('ArrowRight');
  await expect(page.getByRole('tab',{name:'Action Center'})).toBeFocused();
  await expect(page.getByRole('heading',{name:'Reply to synthetic sender'})).toBeVisible();
  await page.getByRole('button',{name:'Complete',exact:true}).click();
  await page.getByRole('button',{name:'Completed'}).click();
  await expect(page.getByRole('heading',{name:'Reply to synthetic sender'})).toBeVisible();
  await page.getByRole('button',{name:'Open source'}).click();
  await page.getByRole('dialog').getByRole('button',{name:'Open in inbox'}).click();
  await expect(page.getByRole('dialog')).toHaveCount(0);
  await expect(page.getByRole('tab',{name:'Inbox'})).toHaveAttribute('aria-selected','true');
  await expect(page.getByText('Showing the email that produced the selected action.')).toBeVisible();
  await expect(page.getByRole('article',{name:'Synthetic email 0',exact:true})).toBeVisible();
  await expect(page.getByRole('article',{name:'Synthetic email 1',exact:true})).toHaveCount(0);
});
test('an empty Action Center is compact and the message spans the full width',async({page})=>{
  await page.setViewportSize({width:1600,height:900});
  const state=await setup(page);state.actions=[];
  await page.getByRole('tab',{name:'Action Center'}).click();
  const empty=page.locator('.action-empty');
  await expect(empty).toBeVisible({timeout:8000});
  await expect(empty).toContainText('No open actions');
  const list=await page.locator('.action-list').boundingBox(), box=await empty.boundingBox();
  expect(Math.abs(box.width-list.width)).toBeLessThan(2);          // both columns, not half
  expect(box.height).toBeLessThan(220);                             // not stretched
  const title=await page.locator('#panel-actions .section-title, #panel-actions .action-center > :first-child').first().boundingBox();
  const toolbar=await page.locator('.action-toolbar').boundingBox();
  expect(toolbar.y-(title.y+title.height)).toBeLessThan(48);        // no gap above the filters
});

test('the inbox search shows a single clear button',async({page})=>{
  await setup(page);
  const input=page.locator('#email-search');
  await input.fill('synthetic');
  await expect(page.getByRole('button',{name:'Clear search'})).toHaveCount(1);
  // The browser's own clear (x) for type=search is hidden; ours resets the search too.
  // (getComputedStyle can't read this pseudo-element, so check the loaded rule.)
  const hidden=await page.evaluate(()=>[...document.styleSheets].some(sheet=>{
    try{return [...sheet.cssRules].some(rule=>(rule.selectorText||'').includes('#email-search::-webkit-search-cancel-button')
      && /none/.test(rule.style.getPropertyValue('appearance')||rule.style.getPropertyValue('-webkit-appearance')));}
    catch{return false;}
  }));
  expect(hidden).toBe(true);
});

test('Action Center flags only the tasks the AI was unsure about',async({page})=>{
  const state=await setup(page);
  state.actions=[{...state.actions[0]},{...state.actions[0],action_id:8,fingerprint:'b'.repeat(64),title:'Unsure synthetic task',confidence:'medium'}];
  await page.getByRole('tab',{name:'Action Center'}).click();
  const sure=page.locator('.action-card').filter({hasText:'Reply to synthetic sender'});
  const unsure=page.locator('.action-card').filter({hasText:'Unsure synthetic task'});
  await expect(unsure).toBeVisible({timeout:8000});
  await expect(unsure.getByText('Double-check this')).toBeVisible();
  await expect(sure.getByText('Double-check this')).toHaveCount(0);
  await expect(page.locator('.action-card dt',{hasText:'Confidence'})).toHaveCount(0);   // no noisy row
});

test('Action Center opens the source email in a pop-up; Esc and outside clicks close it',async({page})=>{
  await setup(page);
  await page.getByRole('tab',{name:'Action Center'}).click();
  const open=page.getByRole('button',{name:'Open source'});
  await open.click();
  const dialog=page.getByRole('dialog',{name:'Synthetic email 0'});
  await expect(dialog).toBeVisible();
  await expect(dialog).toContainText('Synthetic Sender');
  await expect(dialog).toContainText('It is due on Friday.');               // the full email text
  await expect(dialog.locator('mark')).toHaveText('Please review the synthetic request.'); // the quoted evidence, highlighted
  // Stays in the Action Center: no jump to the Inbox.
  await expect(page.getByRole('tab',{name:'Action Center'})).toHaveAttribute('aria-selected','true');
  await page.keyboard.press('Escape');
  await expect(page.getByRole('dialog')).toHaveCount(0);
  await expect(open).toBeFocused();                                          // focus returns to the opener
  await open.click();
  await expect(dialog).toBeVisible();
  await page.mouse.click(8,8);                                               // outside the panel, on the backdrop
  await expect(page.getByRole('dialog')).toHaveCount(0);
  await open.click();
  await dialog.getByRole('button',{name:'Close source email'}).click();
  await expect(page.getByRole('dialog')).toHaveCount(0);
});
test('Action Center type filter offers only existing types and narrows the list',async({page})=>{
  const state=await setup(page);
  state.actions.push({...state.actions[0],action_id:8,email_id:'synthetic-1',action_type:'payment_required',title:'Pay the venue invoice'});
  await page.getByRole('tab',{name:'Action Center'}).click();
  const typeFilter=page.getByLabel('Filter actions by type');
  await expect(typeFilter.locator('option')).toHaveText(['All types · 2','Reply · 1','Payment · 1']);
  await typeFilter.selectOption('payment_required');
  await expect(page.getByRole('heading',{name:'Pay the venue invoice'})).toBeVisible();
  await expect(page.getByRole('heading',{name:'Reply to synthetic sender'})).toHaveCount(0);
  await typeFilter.selectOption('');
  await expect(page.getByRole('heading',{name:'Reply to synthetic sender'})).toBeVisible();
});
test('Phase 6 explanations keep model rationale separate from correction controls',async({page})=>{
  await setup(page);
  const card=page.getByRole('article',{name:'Synthetic email 0',exact:true});
  await card.getByText('Why this category?').click();
  const panel=card.locator('.classification-explanation');
  await expect(panel.getByRole('button')).toHaveCount(0);
  await expect(panel).toContainText('The message contains a direct request with a deadline.');
  await expect(panel).toContainText('Direct Request');
  // The whole decision: who decided (a fallback here), meaning, past corrections, second opinion.
  await expect(panel).toContainText('Gemini (gemini-3.5-flash-lite) chose Important in 1.3 s. The main Gemini model was unavailable, so the backup Gemini model answered.');
  await expect(panel).toContainText('Direct communication, or something that needs your action or attention.');
  await expect(panel).toContainText('3 similar emails you corrected were shown to the model as examples.');
  await expect(panel).toContainText("The local model would have chosen Spam; the cloud model's decision is the one used.");
  await expect(panel).not.toContainText('Source:');
  await expect(page.getByRole('article',{name:'Synthetic email 0',exact:true}).getByRole('button',{name:'Set label'})).toBeVisible();
  // Without a decision story, the short source line is still shown.
  const older=page.getByRole('article',{name:'Synthetic email 1',exact:true});
  await older.getByText('Why this category?').click();
  await expect(older.locator('.classification-explanation')).toContainText('Source: Local model - synthetic-local-v1');
});
test('Phase 6 usage renders Recharts, window controls, breakdowns and accessible values',async({page})=>{
  await setup(page);
  await page.getByRole('tab',{name:'Usage'}).click();
  await expect(page.locator('.recharts-responsive-container')).toBeVisible();
  await expect(page.locator('.usage-metric').filter({hasText:'AI requests'})).toBeVisible();
  // Only cloud usage counts toward the free-tier limits; local models are not shown.
  await expect(page.locator('.usage-metric').filter({hasText:'Local processed'})).toHaveCount(0);
  await expect(page.getByText('Tokens sent to Gemini and Groq', {exact:false})).toBeVisible();
  await page.getByRole('button',{name:'Month'}).click();
  await expect(page.getByRole('button',{name:'Month'})).toHaveAttribute('aria-pressed','true');
  await page.getByText('View daily token values').click();
  await expect(page.getByRole('columnheader',{name:'Local processed'})).toHaveCount(0);
  await expect(page.getByRole('cell',{name:'150'})).toBeVisible();
});
test('Phase 6 section failures stay local and preserve the inbox',async({page})=>{
  const state=await setup(page);
  state.actionError=503;
  await page.getByRole('tab',{name:'Action Center'}).click();
  await page.getByRole('button',{name:'Due soon'}).click();
  await expect(page.getByRole('alert')).toContainText('Actions could not be loaded.');
  await page.getByRole('tab',{name:'Inbox'}).click();
  await expect(page.getByRole('article',{name:'Synthetic email 0',exact:true})).toBeVisible();
  state.tokenError=503;
  await page.getByRole('tab',{name:'Usage'}).click();
  await page.getByRole('button',{name:'Week',exact:true}).click();
  await expect(page.getByRole('alert')).toContainText('Token analytics could not be loaded.');
});
test('inbox progress is visible and the header reflects durable work',async({page})=>{
  await setup(page);
  const progress=page.getByRole('region',{name:'Inbox work progress'});
  await expect(progress).toContainText('24Fetched & saved');
  await expect(progress).toContainText('1Waiting');
  await expect(progress).toContainText('23Completed');
  await expect(progress).toContainText('Workflow finished 23 of 24');
  await expect(page.locator('.connection-state')).toHaveText('Processing inbox');
});
test('Phase 8 saved-mail intelligence backfill is explicit, bounded and side-effect safe',async({page})=>{
  const state=await setup(page);
  await expect(page.getByText('Intelligence backfill: 2 eligible / 0 active / 0 complete.')).toBeVisible();
  await expect(page.getByText('It never sends historical alerts, marks mail read, or creates automatic reminders.')).toBeVisible();
  await page.getByRole('button',{name:'Analyze up to 20 saved emails'}).click();
  await expect.poll(()=>state.backfillCalls||0).toBe(1);
  await expect(page.getByText('Queued 2 saved emails for analysis.')).toBeVisible();
});
test('security signals for saved mail are captured on request and show progress',async({page})=>{
  const state=await setup(page);
  await expect(page.getByText('Security signals (sender checks, reply paths and links): 20 captured / 0 in progress.')).toBeVisible();
  await page.getByRole('button',{name:'Capture security signals (4)'}).click();
  await expect.poll(()=>state.signalBodies?.length||0).toBe(1);
  expect(state.signalBodies[0]).toEqual({limit:4});
  await expect(page.getByText('Capturing security signals for 4 saved emails.')).toBeVisible();
  await expect(page.getByRole('button',{name:'Capturing security signals...'})).toBeDisabled();
});
test('scam check shows a badge, the evidence for each warning sign, and can be marked as reviewed',async({page})=>{
  const state=await setup(page);
  const card=page.getByRole('article',{name:'Synthetic email 1',exact:true});
  await expect(card.getByText('Possible scam · 88')).toBeVisible();
  await expect(page.getByRole('article',{name:'Synthetic email 2',exact:true}).getByText('Scam check: no warning signs in the text (sender checks pending).')).toBeVisible();
  await expect(page.locator('.stat').filter({hasText:'Risky emails'})).toContainText('1');
  await card.getByText('Scam check: possible scam (88/100)').click();
  await expect(card.getByText('Lookalike sender domain')).toBeVisible();
  await expect(card.getByText('Resembles sbi.co.in')).toBeVisible();
  await expect(card.getByRole('meter',{name:'Scam risk score'})).toHaveAttribute('aria-valuenow','88');
  await card.getByRole('button',{name:"I've checked this email"}).click();
  await expect.poll(()=>state.riskReviewed||false).toBe(true);
  await expect(card.getByText('You marked this as reviewed.')).toBeVisible();
  await expect(page.locator('.stat').filter({hasText:'Risky emails'})).toContainText('0');
});
test('Money tab shows spending, subscriptions and corrections without amounts leaving the browser',async({page})=>{
  test.setTimeout(40000);  // many steps: month changes, two sections, a correction and the source
  const state=await setup(page);
  const summary=page.getByRole('region',{name:'Overview'});
  await expect(summary).toContainText('Spent this month₹1,524');
  await page.getByRole('tab',{name:'Money'}).click();
  const panel=page.locator('#panel-money');
  await expect(panel.getByText('Amounts never leave this computer')).toBeVisible();
  await expect(panel.locator('.money-metric').filter({hasText:/^Spent/})).toContainText('₹1,524');
  await expect(panel.locator('.money-metric').filter({hasText:'Subscriptions'})).toContainText('₹768 / month');
  await expect(panel.getByRole('region',{name:'Spending by month'})).toBeVisible();
  await panel.getByRole('button',{name:'Previous month'}).click();
  await expect.poll(()=>state.ledgerMonths.includes('2026-08')).toBe(true);
  await panel.getByRole('button',{name:'Next month'}).click();
  await panel.locator('.money-views').getByRole('button',{name:'Subscriptions'}).click();
  await expect(panel.getByText('You pay for 2 streaming services (Netflix, Spotify): ₹768 a month.')).toBeVisible();
  await panel.locator('.money-views').getByRole('button',{name:'Transactions'}).click();
  const entry=panel.locator('.money-entry').first();
  await expect(entry).toContainText('₹265');
  await entry.getByRole('button',{name:'Correct'}).click();
  await entry.getByLabel('Amount (INR)').fill('300');
  await entry.getByRole('button',{name:'Save correction'}).click();
  await expect.poll(()=>state.ledgerPatch).toEqual({expected_revision:0,amount_minor:30000});
  await expect(panel.locator('.money-entry').first()).toContainText('corrected by you');
  await expect(panel.locator('.money-entry').first()).toContainText('₹300');
  await panel.locator('.money-entry').first().getByRole('button',{name:'Open source'}).click();
  await expect(page.getByRole('dialog')).toBeVisible();
  await page.keyboard.press('Escape');
});
test('Money tab shows its working and recalculates when you exclude a payment or cancel a subscription',async({page})=>{
  test.setTimeout(40000);  // five reloads (filters, decisions, undo), about 21 s in all
  const state=await setup(page);
  await page.getByRole('tab',{name:'Money'}).click();
  const panel=page.locator('#panel-money');
  const working=panel.locator('.money-calculation');
  await expect(working).toContainText('How these numbers were calculated');
  await expect(working).toContainText('The sum of 4 counted payments');
  await expect(working.locator('.money-left-out')).toContainText('Duplicate copy');
  await expect(working.locator('.money-left-out')).toContainText('Needs your check: possible duplicate');
  await panel.locator('.money-metric').filter({hasText:'Needs your check'}).click();
  await expect(panel.getByRole('region',{name:'Payments to check'})).toContainText('Spice Garden');
  await panel.locator('.money-views').getByRole('button',{name:'Subscriptions'}).click();
  await expect(panel.locator('.money-subscriptions-section .money-equation')).toContainText('₹649 + ₹119 = ₹768 a month');
  await panel.locator('.money-views').getByRole('button',{name:'Transactions'}).click();
  const entry=panel.locator('.money-entry').first();
  await expect(entry.locator('.money-status')).toContainText('Counted');
  await entry.getByRole('button',{name:"Don't count"}).click();
  await expect.poll(()=>state.ledgerDecisions?.[0]).toEqual({target:'entry',key:'synthetic-0',decision:'exclude'});
  await panel.locator('.money-views').getByRole('button',{name:'Overview'}).click();
  await expect(panel.locator('.money-metric').filter({hasText:/^Spent/})).toContainText('₹1,259');
  await panel.locator('.money-views').getByRole('button',{name:'Transactions'}).click();
  await expect(panel.locator('.money-entry').first()).toContainText('Excluded by you');
  await panel.locator('.money-entry').first().getByRole('button',{name:'Undo my choice'}).click();
  await expect.poll(()=>state.ledgerDecisions?.[1]).toEqual({target:'entry',key:'synthetic-0',decision:null});
  await panel.locator('.money-views').getByRole('button',{name:'Subscriptions'}).click();
  await panel.locator('.money-subscription').filter({hasText:'Netflix'}).getByRole('button',{name:'I cancelled it'}).click();
  await expect.poll(()=>state.ledgerDecisions?.[2]).toEqual({target:'subscription',key:'netflix|INR',decision:'cancelled'});
  await expect(panel.locator('.money-subscriptions-section .money-equation')).toContainText('₹119 = ₹119 a month');
  await panel.locator('.money-views').getByRole('button',{name:'Overview'}).click();
  await expect(panel.locator('.money-metric').filter({hasText:'Subscriptions'})).toContainText('₹119 / month');
  await panel.locator('.money-views').getByRole('button',{name:'Subscriptions'}).click();
  await expect(panel.locator('.money-ended')).toContainText('Ended, cancelled or removed (1)');
});
test('Invested counts each SIP installment once, with its proof, and is never spending',async({page})=>{
  const state=await setup(page);
  state.investmentsIncomplete=true;
  await expect(page.getByRole('tab').nth(1)).toHaveText('Money');  // right after Inbox
  await page.getByRole('tab',{name:'Money'}).click();
  const panel=page.locator('#panel-money');
  await expect(panel.locator('.money-metric').filter({hasText:/^Invested/})).toContainText('₹4,000');
  await expect(panel.locator('.money-metric').filter({hasText:/^Invested/})).toContainText('4 installments · incomplete');
  await panel.locator('.money-metric').filter({hasText:/^Invested/}).click();
  const invested=panel.getByRole('region',{name:'Invested',exact:true});
  await expect(invested).toContainText('Alpha ₹3,000 + Beta ₹1,000 = ₹4,000');
  await expect(invested).toContainText('4 installments in 2 funds, proved by 6 confirmation emails');
  // A fund's total is shown as its installments, never as one payment.
  const alpha=invested.getByRole('list',{name:'Each fund and its installments'}).getByRole('listitem').filter({hasText:'Alpha'});
  await expect(alpha).toContainText('2 SIP installments');
  await expect(alpha).toContainText('₹2,500 + ₹500 =');
  await expect(alpha).toContainText('₹3,000');
  await expect(invested.locator('.money-warning')).toContainText('Incomplete: 4 of your usual 6 installments');
  await expect(invested.locator('.money-warning')).toContainText('no confirmation found for Gamma');
  await expect(invested).toContainText('A notice is a schedule, never counted.');
  await expect(invested).toContainText('1 platform order email (for example "SIP order placed") is not counted');
  await expect(invested).toContainText('investment emails reach AI services only as "an investment record"');
  await invested.getByText('All 4 installments with their proof').click();
  await expect(invested.locator('.money-installments li')).toHaveCount(4);
  await invested.locator('.money-installments li').first().getByRole('button',{name:'Fund house confirmation'}).click();
  await expect(page.getByRole('dialog')).toBeVisible();
  await page.keyboard.press('Escape');
});
test('a real investment confirmation sorted into Spam is flagged in the Inbox and in Money',async({page})=>{
  const state=await setup(page);
  state.investmentInSpam=true;
  state.rows.unshift({...state.rows[0],id:'inv-spam',subject:'Investment record',effective_category:'SPAM',prediction:'SPAM',human_label:null,risk:undefined,
    investment:{description:'an investment transaction confirmation from a mutual fund registrar',known_sender:true,auth_failed:false}});
  state.rows.unshift({...state.rows[0],id:'inv-fake',subject:'Investment record (fake)',
    investment:{description:'an investment transaction confirmation from a mutual fund registrar',known_sender:true,auth_failed:true}});
  await page.reload();
  const real=page.locator('article').filter({hasText:'Investment record'}).filter({hasNotText:'fake'}).first();
  await expect(real.locator('.investment-notice')).toContainText('This looks like a genuine investment transaction confirmation from a mutual fund registrar, from a known sender. Check it before treating it as spam.');
  const fake=page.locator('article').filter({hasText:'Investment record (fake)'});
  await expect(fake.locator('.investment-notice.danger')).toContainText('failed the sender checks. It may be a scam');
  await page.getByRole('tab',{name:'Money'}).click();
  await page.locator('#panel-money').getByRole('button',{name:'Investments'}).click();
  await expect(page.locator('#panel-money .money-investments')).toContainText('1 investment record was sorted into Spam. It is still counted here');
});
test('Money sections: categories, filters and export, subscriptions, investments and one review queue',async({page})=>{
  test.setTimeout(45000);
  const state=await setup(page);
  state.renewSoon=new Date(Date.now()+5*86400000).toISOString().slice(0,10);
  await page.getByRole('tab',{name:'Money'}).click();
  const panel=page.locator('#panel-money');
  const where=panel.getByRole('region',{name:'Spending by category'});
  await expect(where).toContainText('Food delivery');
  await expect(where).toContainText('Alcohol counts as Food and dining');
  await where.getByRole('button',{name:/Food delivery/}).first().click();
  await expect(where.getByRole('button',{name:/Food delivery/}).first()).toHaveAttribute('aria-pressed','true');
  await expect(where.locator('.chart-legend li.dim')).toHaveCount(1);   // the other category dims
  await where.getByRole('button',{name:/Show these payments: Food delivery/}).click();
  await expect.poll(()=>state.ledgerQueries.some(query=>query.includes('category=food_delivery')&&query.includes('status=counted')),{timeout:15000}).toBe(true);
  await expect(panel.getByRole('button',{name:'Transactions'})).toHaveAttribute('aria-pressed','true');
  const entry=panel.locator('.money-entry').first();
  await expect(entry.locator('.money-category-chip .chip-label')).toHaveText('Food delivery');
  await entry.getByLabel('Category for every payment from Swiggy').selectOption('groceries');
  await expect.poll(()=>state.categoryChoices?.[0],{timeout:15000}).toEqual({merchant_key:'swiggy',category:'groceries'});
  await expect(panel.locator('.money-entry').first().locator('.money-category-chip .chip-label')).toHaveText('Groceries');
  await panel.locator('.money-entry').first().getByLabel('Category for every payment from Swiggy').selectOption('__auto');
  await expect.poll(()=>state.categoryChoices?.[1],{timeout:15000}).toEqual({merchant_key:'swiggy',category:null});
  await panel.getByPlaceholder('Search merchant, quote or category').fill('swig');
  await expect.poll(()=>state.ledgerQueries.some(query=>query.includes('search=swig')),{timeout:15000}).toBe(true);
  await panel.getByLabel('All months').check();
  await expect.poll(()=>state.ledgerQueries.some(query=>!query.includes('month=')&&query.includes('search=swig')),{timeout:15000}).toBe(true);
  state.exportQueries=[];
  await page.route('**/ledger/export.csv**',route=>(state.exportQueries.push(route.request().url()),route.fulfill({status:200,headers:{'content-type':'text/csv','content-disposition':'attachment; filename="mailmind-transactions-all.csv"','access-control-allow-origin':'http://127.0.0.1:18106','access-control-allow-credentials':'true','access-control-expose-headers':'Content-Disposition'},body:'date,merchant\n'})));
  const download=page.waitForEvent('download');
  await panel.getByRole('button',{name:'Export CSV'}).click();
  expect((await download).suggestedFilename()).toBe('mailmind-transactions-all.csv');
  // A month with nothing never downloads an empty file: it exports every month and says so.
  await panel.getByRole('checkbox',{name:'All months'}).uncheck();
  await panel.getByPlaceholder('Search merchant, quote or category').fill('');
  await panel.getByRole('button',{name:'Not counted',exact:true}).click();
  await expect(panel.locator('.breakdown-empty')).toBeVisible({timeout:15000});
  const exported=state.exportQueries.length;
  const second=page.waitForEvent('download');
  await panel.getByRole('button',{name:'Export CSV'}).click();
  await second;
  expect(state.exportQueries[exported]).not.toContain('month=');
  await expect(panel.getByRole('status').filter({hasText:'so the file has every month'})).toBeVisible();
  await panel.locator('.money-views').getByRole('button',{name:'Subscriptions'}).click();
  await expect(panel.getByRole('region',{name:'Renewals in the next 60 days'})).toContainText('Netflix');
  await panel.getByRole('region',{name:'Subscription history'}).getByText('Netflix').first().click();
  await expect(panel.getByRole('region',{name:'Subscription history'})).toContainText('Up ₹10');
  await panel.locator('.money-views').getByRole('button',{name:'Investments'}).click();
  await expect(panel.getByRole('region',{name:'Invested by month'})).toContainText('Alpha');
  await expect(panel.getByRole('region',{name:'This month by fund'})).toContainText('Beta');
  await panel.getByRole('button',{name:/Needs your check/}).click();
  await expect(panel.getByRole('region',{name:'Payments to check'})).toContainText('Spice Garden');
  await expect(panel.getByRole('region',{name:'Investment confirmations to check'})).toContainText('Layout not known yet');
});
test('Money filters reload at once with a visible loading state, and the review count is the same everywhere',async({page})=>{
  const state=await setup(page);
  await page.getByRole('tab',{name:'Money'}).click();
  const panel=page.locator('#panel-money');
  // The card, the section badge and the queue show one number from the first paint.
  await expect(panel.locator('.money-metric').filter({hasText:'Needs your check'})).toContainText('2');
  await expect(panel.locator('.money-views .money-count')).toHaveText('2');
  // REGRESSION (seen in use): the list's "Needs your check" chip filtered this
  // month's payments and showed 0 while the card and the queue said 1. It now
  // opens the queue and shows the same number.
  await panel.locator('.money-views').getByRole('button',{name:'Transactions'}).click();
  const chip=panel.locator('.money-review-link');
  await expect(chip).toContainText('2');
  await expect(panel.locator('.money-filters').getByRole('button',{name:'Needs your check',exact:true})).toHaveCount(0);
  await chip.click();
  await expect(panel.locator('.money-views').getByRole('button',{name:/Needs your check/})).toHaveAttribute('aria-pressed','true');
  await expect(panel.getByRole('region',{name:'Payments to check'})).toBeVisible();
  await panel.locator('.money-views').getByRole('button',{name:'Overview'}).click();
  // A filter reloads straight away (not at the next poll) and says so meanwhile.
  await page.route('**/ledger/entries**',async route=>{await new Promise(resolve=>setTimeout(resolve,900));await route.fallback();});
  const before=state.ledgerQueries.length;
  await panel.locator('.money-views').getByRole('button',{name:'Transactions'}).click();
  await panel.locator('.money-filter-bar').getByRole('combobox',{name:'Category'}).selectOption('groceries');
  await expect(panel.getByRole('status').filter({hasText:'Updating'})).toBeVisible({timeout:1500});
  // The rows are covered by a loading state; the filters above stay usable.
  const listLoading=panel.locator('.money-list-loading');
  await expect(listLoading).toContainText('Loading transactions',{timeout:1500});
  await expect(panel.locator('.money-filter-bar').getByRole('combobox',{name:'Paid by'})).toBeEnabled();
  await expect.poll(()=>state.ledgerQueries.slice(before).some(query=>query.includes('category=groceries')),{timeout:2500}).toBe(true);
  await expect(panel.locator('.money-body')).toHaveAttribute('aria-busy','false',{timeout:5000});
  await expect(listLoading).toHaveCount(0);
  // Paid by reloads at once too (it used to wait for the next poll, with no sign of loading).
  const beforeMethod=state.ledgerQueries.length;
  await panel.locator('.money-filter-bar').getByRole('combobox',{name:'Paid by'}).selectOption('card');
  await expect(listLoading).toBeVisible({timeout:1500});
  await expect.poll(()=>state.ledgerQueries.slice(beforeMethod).some(query=>query.includes('method=card')),{timeout:2500}).toBe(true);
  await expect(listLoading).toHaveCount(0,{timeout:5000});
  // Switching sections needs no reload and lands at the top of the Money tab.
  await page.evaluate(()=>window.scrollTo(0,document.body.scrollHeight));
  const reads=state.ledgerQueries.length;
  await panel.locator('.money-views').getByRole('button',{name:/Needs your check/}).click();
  await expect(panel.getByRole('region',{name:'Payments to check'})).toBeVisible();
  await expect(panel.locator('.money-views')).toBeInViewport();
  expect(state.ledgerQueries.length-reads).toBeLessThanOrEqual(1);
});
test('Open in Inbox shows that the source email is being found, never the previous list',async({page})=>{
  await setup(page);
  await page.route('**/emails?**',async route=>{if(route.request().url().includes('email_id='))await new Promise(resolve=>setTimeout(resolve,1200));await route.fallback();});
  await page.getByRole('tab',{name:'Money'}).click();
  await page.locator('#panel-money .money-views').getByRole('button',{name:'Transactions'}).click();
  await page.locator('#panel-money .money-entry').first().getByRole('button',{name:'Open source'}).click();
  const dialog=page.getByRole('dialog');
  await expect(dialog).toBeVisible();
  await dialog.getByRole('button',{name:'Open in inbox'}).click();
  const finding=page.getByRole('status').filter({hasText:'Finding the source email'});
  await expect(finding).toBeVisible({timeout:1500});
  await expect(page.locator('#emails')).toHaveCount(0);
  await expect(finding).toHaveCount(0,{timeout:8000});
  await expect(page.locator('#emails')).toBeVisible();
});
test('Plan ahead: festivals from last year with the working, trips and the next 30 days',async({page})=>{
  const state=await setup(page);
  await page.getByRole('tab',{name:'Money'}).click();
  const panel=page.locator('#panel-money');
  await panel.locator('.money-views').getByRole('button',{name:'Plan ahead'}).click();
  const next=panel.getByRole('region',{name:'Next 30 days'});
  await expect(next).toContainText('₹649 + ₹3,000 = ₹3,649 going out in the next 30 days');
  await expect(next).toContainText('expected: your last two months were each this amount');
  const festivals=panel.getByRole('region',{name:'Festivals'});
  const diwali=festivals.locator('.plan-card').filter({hasText:'Diwali'});
  await expect(diwali).toContainText('Set aside ₹195.66 a week for 46 weeks (₹195.66 × 46 = ₹9,000.36), which covers the ₹9,000 below.');
  await diwali.getByText('How this was worked out').click();
  await expect(diwali).toContainText('2 counted payments');
  await expect(diwali).toContainText('₹100 a day on average');
  await expect(diwali.locator('.plan-payments li')).toHaveCount(2);
  await expect(festivals.locator('.plan-card').filter({hasText:'Holi'})).toContainText('Nothing is estimated.');
  await expect(festivals).not.toContainText('Eid');
  await expect(festivals.locator('.plan-dates-missing')).toHaveCount(0);
  // REGRESSION (20 Nov): a festival already under way is "On now", never a saving plan.
  // And a festival with no date in the table is named, never dropped silently.
  state.festivalOnNow=true; state.datesMissing=true;
  await page.reload();
  await page.getByRole('tab',{name:'Money'}).click();
  await panel.locator('.money-views').getByRole('button',{name:'Plan ahead'}).click();
  const onNow=panel.getByRole('region',{name:'Festivals'}).locator('.plan-on-now');
  await expect(onNow).toContainText('On now');
  await expect(onNow).toContainText('Christmas and New Year');
  await expect(panel.getByRole('region',{name:'Festivals'}).locator('.plan-dates-missing')).toContainText('Dates for Diwali after 2030 are not loaded yet, so it is left out of this plan and the reminders.');
  await expect(panel.getByRole('region',{name:'Festivals'}).locator('.plan-quiet summary')).not.toContainText('Christmas');
  const trips=panel.getByRole('region',{name:'Trips'});
  await expect(trips).toContainText('Booking already paid: ₹2,500');
  await expect(trips).toContainText('No past trip in your saved mail to compare with');
  await expect(panel.getByRole('group',{name:'Month'})).toHaveCount(0);  // the plan looks ahead, not at one month
});
test('plan-ahead reminders: shown above the tabs with the disclaimer, open the plan, and dismiss',async({page})=>{
  const state=await setup(page);
  const bar=page.getByRole('region',{name:'Plan-ahead reminders'});
  await expect(bar).toContainText('Christmas and New Year is about 5 weeks away');
  await expect(bar).toContainText('Calculated from your previous spending habits');
  await expect(bar).not.toContainText('₹');  // a reminder never carries an amount
  await bar.getByRole('button',{name:'Open Plan ahead'}).click();
  await expect(page.getByRole('tab',{name:'Money'})).toHaveAttribute('aria-selected','true');
  const panel=page.locator('#panel-money');
  await expect(panel.locator('.money-views').getByRole('button',{name:'Plan ahead'})).toHaveAttribute('aria-pressed','true');
  await expect(panel.getByRole('note')).toContainText('Projections, not guarantees.');
  await bar.getByRole('button',{name:'Dismiss: Christmas and New Year is about 5 weeks away'}).click();
  await expect.poll(()=>state.reminderDismissed).toBe('festival:christmas_new_year:2026-12-25:8w');
  await expect(bar).toHaveCount(0);
});
test('Money dashboard: every tile opens its section, and the summary is slim outside the Inbox',async({page})=>{
  await setup(page);
  await expect(page.locator('.stats-grid, .stats')).not.toHaveCount(0);
  await page.getByRole('tab',{name:'Money'}).click();
  const strip=page.locator('.stats-strip');
  await expect(strip).toHaveClass(/stats-strip/);
  await expect(strip).toContainText('Spent this month₹1,524');
  // One investment number only: the counted bar leaves investments to Invested.
  const counted=page.getByRole('region',{name:'What was counted'});
  await expect(counted.locator('.counted-legend').first()).not.toContainText('Investment');
  await expect(counted.locator('.counted-legend.apart')).not.toContainText('Investment');
  await expect(counted).toContainText('Investments are not spending');
  // Left-out amounts sit apart, each marked as not added.
  await expect(counted.locator('.counted-apart')).toContainText('Not added to any total');
  await expect(counted.locator('.counted-legend.apart li').first()).toContainText('₹265not added');
  await expect(counted.locator('.counted-legend').first()).not.toContainText('Duplicate');
  const panel=page.locator('#panel-money');
  const views=panel.locator('.money-views');
  const opens=async(tile,link,section)=>{
    await panel.getByRole('region',{name:tile}).getByRole('button',{name:link}).click();
    await expect(views.getByRole('button',{name:section})).toHaveAttribute('aria-pressed','true');
    await views.getByRole('button',{name:'Overview'}).click();
  };
  await opens('Spending by category',/^Transactions/,'Transactions');
  await opens('Coming up',/^Plan ahead/,'Plan ahead');
  await opens('Subscriptions overview',/^Subscriptions/,'Subscriptions');
  // The counted bar: one click on a part shows those payments.
  await panel.getByRole('button',{name:/^Counted as spent: .*show these payments/}).click();
  await expect(views.getByRole('button',{name:'Transactions'})).toHaveAttribute('aria-pressed','true');
  await expect(panel.locator('.filter-chips')).toContainText('Counted');
  await panel.getByRole('button',{name:/Overview/}).first().click();
  // Months move with the arrow keys.
  await views.getByRole('button',{name:'Overview'}).focus();
  await page.keyboard.press('ArrowLeft');
  await expect(panel.getByRole('group',{name:'Month'})).toContainText('August 2026');
});
test('Money figures: Spent opens the payments that add up to it, the working lists them in place',async({page})=>{
  const state=await setup(page);
  await page.getByRole('tab',{name:'Money'}).click();
  const panel=page.locator('#panel-money');
  // A figure opens a pop-up with its payments and the sum written out.
  await panel.locator('.money-metrics').getByRole('button',{name:/^Spent/}).click();
  const dialog=page.getByRole('dialog',{name:/How Spent adds up/});
  await expect(dialog).toBeVisible();
  await expect(dialog.locator('.payment-lines li')).toHaveCount(1);
  await expect(dialog.locator('.payment-lines li')).toContainText('Swiggy');
  await expect(dialog.locator('.payment-sum')).toContainText('₹265 = ₹265');
  // The fake server lists one ₹265 payment for a ₹1,524 card: the pop-up says so instead of hiding it.
  await expect(dialog.locator('.money-warning')).toContainText('the card shows ₹1,524');
  expect(state.ledgerQueries.some(query=>query.includes('status=all')&&query.includes('limit=100'))).toBe(true);
  await page.keyboard.press('Escape');
  await expect(dialog).toHaveCount(0);
  // Net shows spent less refunds.
  await panel.locator('.money-metrics').getByRole('button',{name:/^Net/}).click();
  await expect(page.getByRole('dialog',{name:/How Net adds up/})).toContainText('Net = ₹265 − ₹0 = ₹265');
  await page.getByRole('dialog').getByRole('button',{name:'Close',exact:true}).click();
  // "Show them" lists the payments in place: no jump to Transactions.
  await panel.locator('#money-working summary').click();
  await panel.locator('#money-working').getByRole('button',{name:'Show them'}).first().click();
  await expect(panel.locator('#money-working .payment-lines')).toContainText('Swiggy');
  await expect(panel.locator('.money-views').getByRole('button',{name:'Overview'})).toHaveAttribute('aria-pressed','true');
  await panel.locator('#money-working').getByRole('button',{name:'Hide'}).click();
  await expect(panel.locator('#money-working .payment-lines')).toHaveCount(0);
});
test('Money charts: every category is drawn, none folded into Other, and the status chips sit in the filter row',async({page})=>{
  await setup(page);
  await page.getByRole('tab',{name:'Money'}).click();
  const panel=page.locator('#panel-money');
  await expect(panel.getByRole('region',{name:'Spending by category'})).not.toContainText('Other');
  await expect(panel.getByRole('region',{name:'Spending by month'}).locator('.chart-legend')).not.toContainText('Other');
  await panel.locator('.money-views').getByRole('button',{name:'Transactions'}).click();
  // All, Counted and Not counted are in the same row as the search and filters.
  const bar=panel.locator('.money-filter-bar');
  await expect(bar.getByRole('group',{name:'Show transactions'})).toBeVisible();
  await expect(bar.getByRole('button',{name:'Counted',exact:true})).toBeVisible();
  await expect(bar.locator('.money-search input')).toBeVisible();
});
test('Money: how you paid, credit cards, a way back to the whole chart, and filters only beside the search',async({page})=>{
  const state=await setup(page);
  await page.getByRole('tab',{name:'Money'}).click();
  const panel=page.locator('#panel-money');
  // How you paid: each way with its count; a click lists those payments.
  const paid=panel.getByRole('region',{name:'How you paid'});
  await expect(paid).toContainText('UPI');
  await expect(paid).toContainText('3 payments');
  // Credit cards: spent by card, and the statement listed but not added.
  const cards=panel.getByRole('region',{name:'Credit cards'});
  await expect(cards).toContainText('₹649');
  await expect(cards.locator('.statement-list')).toContainText('Synthetic Card');
  await expect(cards.locator('.statement-list')).toContainText('not added');
  // Each statement shows its bill: the unpaid one when it is due, the paid one with its payment email.
  const due=cards.locator('.statement-list li').first(), paidBill=cards.locator('.statement-list li').nth(1);
  await expect(due.locator('.statement-bill.due')).toContainText('Due');
  await expect(due.getByRole('button',{name:'Open the statement for Synthetic Card'})).toBeVisible();
  await expect(paidBill.locator('.statement-bill.paid')).toContainText('Paid ₹5,200');
  await expect(paidBill.getByRole('button',{name:'Open the payment email for Synthetic Card'})).toBeVisible();
  // Statements and bill payments open as their own Paid by choice, never mixed with Card.
  await cards.getByRole('button',{name:'Show statements and bill payments'}).click();
  await expect.poll(()=>state.ledgerQueries.some(query=>query.includes('method=card_bill'))).toBe(true);
  const paidBy=panel.locator('.money-filter-bar').getByRole('combobox',{name:'Paid by'});
  await expect(paidBy).toHaveValue('card_bill');
  await expect(paidBy.locator('option[value="card_bill"]')).toHaveText('Card bills and payments · 3');
  await expect(paidBy.locator('option[value="card"]')).toHaveText('Card · 1');
  await panel.locator('.money-views').getByRole('button',{name:'Overview'}).click();
  // The pie: highlight one category, then Show all brings every category back.
  const where=panel.getByRole('region',{name:'Spending by category'});
  await where.getByRole('button',{name:/Food delivery/}).first().click();
  await expect(where.locator('.chart-legend li.dim')).toHaveCount(1);
  await where.getByRole('button',{name:'Show all',exact:true}).click();
  await expect(where.locator('.chart-legend li.dim')).toHaveCount(0);
  // A payment method opens Transactions filtered by it.
  await paid.getByRole('button',{name:/^Card: /}).click();
  await expect.poll(()=>state.ledgerQueries.some(query=>query.includes('method=card'))).toBe(true);
  // One Overview button only (the section tab), and the filters in force sit under the search row.
  await expect(panel.getByRole('button',{name:'Overview',exact:true})).toHaveCount(1);
  await expect(panel.locator('.money-back')).toHaveCount(0);
  await expect(panel.locator('.filters-in-use')).toContainText('Paid by Card');
  await expect(panel.locator('.money-filter-bar').getByLabel('Paid by')).toHaveValue('card');
  await panel.locator('.filters-in-use').getByRole('button',{name:'Clear all'}).click();
  await expect(panel.locator('.filters-in-use')).toHaveCount(0);
});
test('Ask: suggested questions stay beside the answer, with the facts of the answer',async({page})=>{
  await setup(page);
  await page.getByRole('tab',{name:'Ask'}).click();
  const panel=page.locator('#panel-ask');
  await expect(panel.locator('.ask-placeholder')).toContainText('Your answer appears here.');
  const suggestions=panel.getByRole('list',{name:'Example questions'});
  await expect(suggestions.getByRole('button')).toHaveCount(4);
  await suggestions.getByRole('button',{name:/Which emails still need a reply/}).click();
  await expect(panel.getByText('Please review the synthetic request by Friday.')).toBeVisible();
  const details=panel.getByRole('region',{name:'About this answer'});
  await expect(details).toContainText('Citations verified');
  await expect(details).toContainText('1 of 2');
  await expect(suggestions.getByRole('button')).toHaveCount(4);   // still there after the answer
});
test('Credit-card bills: the next one due on the dashboard, and every bill with its status in Plan ahead',async({page})=>{
  await setup(page);
  await page.getByRole('tab',{name:'Money'}).click();
  const panel=page.locator('#panel-money');
  const cards=panel.getByRole('region',{name:'Credit cards'});
  await expect(cards.locator('.next-bill')).toContainText('Next bill due');
  await expect(cards.locator('.next-bill')).toContainText('₹8,450');
  await expect(cards.locator('.next-bill')).toContainText('in 8 days');
  await expect(cards.locator('.next-bill')).toContainText('minimum ₹430');
  await cards.locator('.next-bill').click();
  await expect(panel.locator('.money-views').getByRole('button',{name:'Plan ahead'})).toHaveAttribute('aria-pressed','true');
  const bills=panel.getByRole('region',{name:'Credit-card bills'});
  await expect(bills.locator('.card-bill')).toHaveCount(2);
  await expect(bills.locator('.card-bill.due')).toContainText('Due 28 Nov 2026, in 8 days');
  await expect(bills.locator('.card-bill.paid')).toContainText('Paid ₹5,200 on 25 Oct 2026');
});
test('today comes from the server clock: shown by the month, ringed in the calendar',async({page})=>{
  const state=await setup(page);
  await page.getByRole('tab',{name:'Money'}).click();
  const panel=page.locator('#panel-money');
  await expect(panel.locator('.money-today')).toContainText('Today, 20 Nov 2026');
  await panel.locator('.money-views').getByRole('button',{name:'Transactions'}).click();
  await panel.locator('.money-today').getByRole('button',{name:'This month'}).click();
  await expect.poll(()=>state.ledgerMonths.includes('2026-11')).toBe(true);
  await expect(panel.getByRole('group',{name:'Month'})).toContainText('November 2026');
  const today=panel.locator('.calendar-day[aria-current="date"]');
  await expect(today).toHaveCount(1);
  await expect(today).toHaveText('20');
  await expect(today).toHaveClass(/today/);
  await expect(panel.locator('.money-today').getByRole('button',{name:'This month'})).toHaveCount(0);
});
test('Coming up names a festival only in the 3 weeks before its day',async({page})=>{
  const state=await setup(page);
  await page.getByRole('tab',{name:'Money'}).click();
  const coming=page.getByRole('region',{name:'Coming up'});
  await expect(coming).toContainText('Next 30 days');
  await expect(coming).not.toContainText('Diwali');   // 343 days away: Plan ahead only
  state.festivalSoon=true;
  await page.reload();
  await page.getByRole('tab',{name:'Money'}).click();
  await expect(coming.locator('.coming-festival')).toContainText('Christmas and New Year on 8 Dec 2026, in 18 days · set aside ₹1,500 a week');
  await expect(coming).not.toContainText('Diwali');
});
test('Teach MailMind asks about a payee once, and My rules can undo it',async({page})=>{
  test.setTimeout(40000);
  const state=await setup(page);
  await page.getByRole('tab',{name:'Money'}).click();
  const panel=page.locator('#panel-money');
  await panel.locator('.money-views').getByRole('button',{name:/^Needs your check/}).click();
  const teach=panel.getByRole('region',{name:'Teach MailMind'});
  await expect(teach).toContainText('Bluecanvas Studio');
  await expect(teach).toContainText('2 payments');
  // A payment from a bank alert says where it came from.
  await expect(panel.locator('.money-entry-bank').first()).toHaveText('Bank alert · HDFC Bank · ••4821 · UPI');
  const form=teach.getByRole('form',{name:'What is Bluecanvas Studio'});
  await form.getByLabel('Company name').fill('BlueCanvas Design');
  await expect(form.getByRole('button',{name:'Save for every payment'})).toBeDisabled();  // a spending answer needs its category
  await form.getByLabel('Category').selectOption('groceries');
  await form.getByRole('button',{name:'Save for every payment'}).click();
  await expect.poll(()=>state.teachAnswers?.[0],{timeout:15000}).toEqual({payee_key:'bluecanvas studio',action:'answer',name:'BlueCanvas Design',kind:'spending',category:'groceries'});
  await expect(panel.getByRole('region',{name:'Teach MailMind'})).toHaveCount(0,{timeout:15000});  // never asked again
  await panel.locator('.money-views').getByRole('button',{name:'Transactions'}).click();
  const rules=panel.locator('.money-rules-list');
  await rules.locator('summary').click();
  await expect(rules).toContainText('BlueCanvas Design');
  await expect(rules).toContainText('Groceries');
  await rules.getByRole('button',{name:'Undo the rule for BlueCanvas Design'}).click();
  await expect.poll(()=>state.ruleDeletes?.[0],{timeout:15000}).toBe('bluecanvas studio');
});
test('Money tab fits a narrow screen',async({page})=>{
  await page.setViewportSize({width:375,height:812});await setup(page);
  await page.getByRole('tab',{name:'Money'}).click();
  const fits=()=>page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth);
  await expect(page.locator('#panel-money .money-dashboard')).toBeVisible();
  await expect.poll(fits).toBe(true);
  for (const name of ['Transactions','Subscriptions','Investments','Plan ahead']) {
    await page.locator('#panel-money .money-views').getByRole('button',{name}).click();
    await expect.poll(fits,{message:name+' fits'}).toBe(true);
  }
  await page.locator('#panel-money .money-views').getByRole('button',{name:'Transactions'}).click();
  await expect(page.locator('#panel-money .money-entry').first()).toBeVisible();
});
test('Ask tab answers with verified citations that open the source email',async({page})=>{
  const state=await setup(page);
  await page.getByRole('tab',{name:'Ask'}).click();
  const panel=page.locator('#panel-ask');
  await expect(panel.getByText('Every sentence cites your email')).toBeVisible();
  await panel.getByLabel('Your question').fill('When is the synthetic request due?');
  await panel.getByRole('button',{name:'Ask',exact:true}).click();
  await expect.poll(()=>state.asked).toEqual({question:'When is the synthetic request due?'});
  await expect(panel.getByText('Please review the synthetic request by Friday.')).toBeVisible();
  await panel.getByText('How this was answered (3 steps)').click();
  await expect(panel.getByText('Searched "synthetic request": 3 matches')).toBeVisible();
  await expect(panel.getByText('1/2 citations verified · 1 unverified sentence removed',{exact:false})).toBeVisible();
  await panel.getByRole('button',{name:'Source 1: Synthetic email 0'}).click();
  await expect(page.getByRole('dialog')).toBeVisible();
  await expect(page.getByRole('dialog').locator('mark')).toHaveText('It is due on Friday');
  await page.keyboard.press('Escape');
});
test('Follow-ups tab: pick a sent email, get a draft, copy it and open the Gmail thread',async({page,context})=>{
  await context.grantPermissions(['clipboard-read','clipboard-write']);
  const state=await setup(page);
  await page.getByRole('tab',{name:'Follow-ups'}).click();
  const panel=page.locator('#panel-follow-ups');
  await expect(panel.getByText('Which email do you want to follow up on?')).toBeVisible();
  await expect.poll(()=>state.sentRefreshes||0).toBe(1);
  await expect(panel.getByText('No reply · 4 days')).toBeVisible();
  await panel.getByRole('button',{name:/Application for Backend Engineer/}).click();
  await expect.poll(()=>state.draftRequest).toEqual({message_id:'sent-1',length:'standard'});
  await expect(panel.getByRole('region',{name:'Thread summary'})).toContainText('I applied for the Backend Engineer role.');
  const box=panel.getByLabel('Your follow-up (edit anything before copying)');
  await expect(box).toHaveValue(/^Dear Ms\. Menon,/);
  await expect(panel.getByText('Passed every check',{exact:false})).toBeVisible();
  await expect(panel.getByRole('link',{name:'Open in Gmail'})).toHaveAttribute('href','https://mail.google.com/mail/u/?authuser=interview%40example.test#all/thread-1');
  await panel.getByRole('button',{name:'Copy'}).click();
  await expect(panel.getByRole('button',{name:'Copied'})).toBeVisible();
  // Windows clipboards store line breaks as CRLF.
  expect((await page.evaluate(()=>navigator.clipboard.readText())).replace(/\r\n/g,'\n')).toContain('Regards,\nArjun Nair');
  await expect.poll(()=>state.draftMarked).toEqual({status:'copied'});
  await expect(panel.getByText('MailMind never sends mail.',{exact:false})).toBeVisible();
});
test('daily brief shows cited sentences and runs proposals only when approved',async({page})=>{
  const state=await setup(page);
  const brief=page.getByRole('region',{name:'Daily brief'});
  await expect(brief.getByText('Review the synthetic request by Friday.')).toBeVisible();
  await brief.getByRole('button',{name:'Source 1: Synthetic email 0'}).click();
  await expect(page.getByRole('dialog').locator('mark')).toHaveText('It is due on Friday');
  await page.keyboard.press('Escape');
  await brief.getByText('How this brief was made').click();
  await expect(brief.getByText('Triage chose 2 of 6 items',{exact:false})).toBeVisible();
  expect(state.decisions||[]).toEqual([]);
  await brief.getByRole('button',{name:'Mark done'}).click();
  await expect.poll(()=>state.decisions).toEqual(['0:approve']);
  await expect(brief.getByText('Done',{exact:true})).toBeVisible();
  await brief.getByRole('button',{name:'Draft follow-up'}).click();
  await expect.poll(()=>state.draftRequest).toEqual({message_id:'sent-1',length:'standard'});
  await expect(page.getByRole('tab',{name:'Follow-ups'})).toHaveAttribute('aria-selected','true');
});
test('Usage tab shows the red-team result for a hijacked model',async({page})=>{
  await setup(page);
  await page.getByRole('tab',{name:'Usage'}).click();
  const report=page.getByRole('region',{name:'Security report'});
  await expect(report.getByText('What still gets through')).toBeVisible();
  await expect(report.getByText('1 of 30 attacks still reached you',{exact:false})).toBeVisible();
  await expect(report.getByRole('row',{name:/Instructions hidden from the reader/})).toContainText('0/5');
});
test('account menu and feedback editor work with keyboard and Escape',async({page})=>{
  await setup(page);const trigger=page.getByRole('button',{name:'Account options'});
  await trigger.focus();await page.keyboard.press('Enter');
  await expect(page.getByRole('button',{name:'Switch Google account'})).toBeFocused();
  await page.keyboard.press('ArrowDown');await expect(page.getByRole('button',{name:'Disconnect Google',exact:true})).toBeFocused();
  await page.keyboard.press('Escape');await expect(trigger).toBeFocused();await expect(trigger).toHaveAttribute('aria-expanded','false');
  const card=page.getByRole('article',{name:'Synthetic email 0',exact:true});await card.getByRole('button',{name:'Set label'}).click();
  await expect(card.getByLabel('Correct category')).toBeFocused();await page.keyboard.press('Escape');await expect(card.getByRole('button',{name:'Set label'})).toBeFocused();
});
test('feedback can be changed, moved between lanes and undone',async({page})=>{
  await setup(page);const card=page.getByRole('article',{name:'Synthetic email 0',exact:true});
  await card.getByRole('button',{name:'Set label'}).click();await card.getByLabel('Correct category').selectOption('UPDATES');await card.getByRole('button',{name:'Save category'}).click();
  await expect(page.getByRole('region',{name:'Updates emails',exact:true}).getByRole('article',{name:'Synthetic email 0',exact:true})).toBeVisible();
  await card.getByText('Classification details').click();await expect(card).toContainText('Original primary: IMPORTANT');await expect(card).toContainText('Your feedback: UPDATES · index update pending');
  await card.getByRole('button',{name:'Edit label'}).click();await card.getByLabel('Correct category').selectOption('SPAM');await card.getByRole('button',{name:'Save category'}).click();
  await expect(page.getByRole('region',{name:'Spam emails',exact:true}).getByRole('article',{name:'Synthetic email 0',exact:true})).toBeVisible();
  await card.getByRole('button',{name:'Undo'}).click();await expect(page.getByRole('region',{name:'Important emails',exact:true}).getByRole('article',{name:'Synthetic email 0',exact:true})).toBeVisible();
});
test('failed feedback stays visible without false success',async({page})=>{
  const state=await setup(page);state.feedbackError=500;
  const card=page.getByRole('article',{name:'Synthetic email 0',exact:true});await card.getByRole('button',{name:'Set label'}).click();await card.getByRole('button',{name:'Save category'}).click();
  await expect(page.getByRole('alert')).toContainText('Synthetic feedback save failed.');
  await page.waitForTimeout(200);await expect(page.getByRole('alert')).toBeVisible();
  await expect(card.getByRole('button',{name:'Undo'})).toHaveCount(0);
  await page.getByRole('button',{name:'Dismiss error'}).click();await expect(page.getByRole('alert')).toHaveCount(0);
});
test('pending feedback blocks duplicate actions',async({page})=>{
  const state=await setup(page);state.feedbackDelay=2000;const button=page.getByRole('article',{name:'Synthetic email 0',exact:true}).getByRole('button',{name:'Confirm'});
  await button.dblclick();await expect(button).toBeDisabled();await expect.poll(()=>state.feedbackCalls).toBe(1);
  await expect(page.getByRole('article',{name:'Synthetic email 0',exact:true}).getByRole('button',{name:'Undo'})).toBeVisible();expect(state.feedbackCalls).toBe(1);
});
test('pagination, search empty results and clearing filters work',async({page})=>{
  await setup(page);await page.getByRole('button',{name:'Next page'}).first().click();await expect(page.getByText('21–24 of 24 matching saved emails')).toBeVisible();
  await page.getByLabel('Search sender, subject, body, or meaning').fill('does-not-exist');
  await expect(page.getByText('No emails match these filters.',{exact:false})).toBeVisible();await page.getByRole('button',{name:'Clear search'}).click();await expect(page.getByText('1–20 of 24 matching saved emails').first()).toBeVisible();
});
test('search and action feedback do not move the viewport or remove the current board',async({page})=>{
  test.setTimeout(45000); // waits ~6 s for a toast to auto-hide; slow under parallel load
  const state=await setup(page);
  await expect(page.locator('.dashboard.booting')).toHaveCount(0); // measure layout after the power-on roll-up
  await page.locator('.filters').scrollIntoViewIfNeeded();
  const position=()=>page.evaluate(()=>({scrollY:window.scrollY,filterTop:document.querySelector('.filters').getBoundingClientRect().top}));
  const before=await position();
  // Hold this search's response open (no timer), so the check below can't race it.
  let releaseSearch;state.searchGate=new Promise(resolve=>{releaseSearch=resolve;});state.holdSearch='does-not-exist';
  await page.getByLabel('Search sender, subject, body, or meaning').fill('does-not-exist');
  await expect.poll(()=>state.heldSearchStarted).toBe(true);
  await expect(page.getByRole('article',{name:'Synthetic email 0',exact:true})).toBeVisible();
  const during=await position();
  expect(Math.abs(during.scrollY-before.scrollY)).toBeLessThanOrEqual(1);
  expect(Math.abs(during.filterTop-before.filterTop)).toBeLessThanOrEqual(1);
  releaseSearch();state.holdSearch=null;
  await expect(page.getByText('No emails match these filters.',{exact:false})).toBeVisible();
  await page.getByRole('button',{name:'Clear search'}).click();
  await expect(page.getByRole('article',{name:'Synthetic email 0',exact:true})).toBeVisible();
  const syncButton=page.getByRole('button',{name:'Sync new messages'});
  await syncButton.scrollIntoViewIfNeeded();
  const beforeAction=await position();
  await syncButton.click();
  // Under parallel load the local mock can be slow; this test is about layout, not speed.
  await expect(page.getByText('Checking Gmail for new messages.')).toBeVisible({timeout:15000});
  const afterAction=await position();
  expect(Math.abs(afterAction.scrollY-beforeAction.scrollY)).toBeLessThanOrEqual(1);
  expect(Math.abs(afterAction.filterTop-beforeAction.filterTop)).toBeLessThanOrEqual(1);
  await expect(page.getByText('Checking Gmail for new messages.')).toHaveCount(0,{timeout:7000});
});
test('older mail loads automatically in small batches near the end of the inbox, without a toast',async({page})=>{
  const state=await setup(page);
  // 24 saved emails at 20 per page: page 1 is already the second-to-last page.
  await expect.poll(()=>state.fetchCalls).toBeGreaterThanOrEqual(1);
  expect(state.fetchBodies[0]).toEqual({limit:20});
  await expect(page.getByRole('button',{name:/Fetch next/})).toHaveCount(0);
  await expect(page.getByText('Loading the next 20 older messages.')).toHaveCount(0);
  await page.getByRole('button',{name:'Sync new messages'}).click();
  await expect.poll(()=>state.syncCalls).toBe(1);
});
test('a search near the end of its results does not load older mail',async({page})=>{
  const state=await setup(page);
  await expect.poll(()=>state.fetchCalls).toBeGreaterThanOrEqual(1);
  const before=state.fetchCalls;
  await page.getByLabel('Search sender, subject, body, or meaning').fill('Synthetic email 1');
  await expect(page.getByRole('article',{name:'Synthetic email 1',exact:true})).toBeVisible();
  await page.waitForTimeout(1500);
  expect(state.fetchCalls).toBe(before);
});
test('history includes timestamps and delivery steps',async({page})=>{
  await setup(page);const card=page.getByRole('article',{name:'Synthetic email 0',exact:true});await card.getByRole('button',{name:'History'}).click();
  await expect(card.getByRole('heading',{name:'Feedback'})).toBeVisible();await expect(card).toContainText('notify · sent');await card.getByRole('button',{name:'Hide history'}).click();await expect(card.getByRole('heading',{name:'Feedback'})).toHaveCount(0);
});
test('narrow screen has no horizontal overflow even with long email text',async({page})=>{
  await page.setViewportSize({width:375,height:812});const state=await setup(page);state.rows[0].sender='LongSender'.repeat(50);state.rows[0].subject='LongSubject'.repeat(40);
  await page.getByRole('button',{name:'Sync new messages'}).click();await expect(page.getByText('Checking Gmail for new messages.')).toBeVisible();
  await expect.poll(()=>page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth)).toBe(true);
  await page.getByRole('tab',{name:'Action Center'}).click();
  await expect.poll(()=>page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth)).toBe(true);
  await page.getByRole('tab',{name:'Usage'}).click();
  await expect.poll(()=>page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth)).toBe(true);
  await page.screenshot({path:'../docs/phase6-mobile.png',fullPage:false});
});
test('animations settle on exact values: counters, share bars, tab pill and panel',async({page})=>{
  await setup(page);
  await page.getByRole('tab',{name:'Usage'}).click();
  const panel=page.locator('#panel-usage');
  await expect(panel).toHaveCSS('opacity','1');
  await expect(page.locator('.usage-metric').filter({hasText:'Total'}).locator('strong')).toHaveText('150');
  await expect(page.locator('.usage-metric').filter({hasText:'Input'}).locator('strong')).toHaveText('120');
  const bar=page.locator('.breakdown-bar').first();
  await expect(bar).toHaveCSS('transform','none');
  await expect(page.getByRole('tab',{name:'Usage'}).locator('.tab-indicator')).toHaveCount(1);
  await expect(page.locator('.tab-indicator')).toHaveCount(1);
});
test('power-on sequence plays once when the dashboard comes up, then ends',async({page})=>{
  await setup(page);
  await expect(page.locator('.dashboard.booting')).toHaveCount(1);
  await expect(page.locator('.dashboard.booting')).toHaveCount(0,{timeout:5000});
  await expect(page.locator('.stat').filter({hasText:'Saved emails'}).locator('strong')).toHaveText('24');
});
test('reduced motion skips the power-on sequence',async({page})=>{
  await page.emulateMedia({reducedMotion:'reduce'});await setup(page);
  await expect(page.locator('.dashboard')).toBeVisible();
  await expect(page.locator('.dashboard.booting')).toHaveCount(0);
  await expect(page.locator('.stat').filter({hasText:'Saved emails'}).locator('strong')).toHaveText('24',{timeout:500});
});
test('reduced motion shows final numbers and bars immediately',async({page})=>{
  await page.emulateMedia({reducedMotion:'reduce'});await setup(page);
  await page.getByRole('tab',{name:'Usage'}).click();
  await expect(page.locator('.usage-metric').filter({hasText:'Total'}).locator('strong')).toHaveText('150',{timeout:500});
  await expect(page.locator('.breakdown-bar').first()).toHaveCSS('transform','none',{timeout:500});
});
test('reduced motion disables hover movement and transitions',async({page})=>{
  await page.emulateMedia({reducedMotion:'reduce'});await setup(page);const card=page.getByRole('article',{name:'Synthetic email 0',exact:true});await card.hover();await expect(card).toHaveCSS('transform','none');await expect(card).toHaveCSS('transition-duration','0s');
});
test('session expiry opens a new local session without asking for a code',async({page})=>{
  const state=await setup(page);state.paired=false;await page.getByRole('button',{name:'Sync new messages'}).click();
  await expect(page.getByRole('button',{name:'Account options'})).toBeVisible();
  await expect(page.getByLabel('Pairing code')).toHaveCount(0);
  await expect(page.getByRole('article',{name:'Synthetic email 0',exact:true})).toBeVisible();
});
test('logout during delayed refresh cannot restore old emails',async({page})=>{
  const state=await setup(page);state.emailsDelay=700;state.emailsStarted=false;
  await page.getByRole('button',{name:'Sync new messages'}).click();await expect.poll(()=>state.emailsStarted).toBe(true);
  await page.getByRole('button',{name:'Account options'}).click();await page.getByRole('button',{name:'Stop processing',exact:true}).click();
  await expect(page.getByRole('button',{name:'Connect Google',exact:true})).toBeVisible();await page.waitForTimeout(850);await expect(page.getByRole('article')).toHaveCount(0);
});
test('refresh outage labels last-known data and disables email mutations',async({page})=>{
  const state=await setup(page);
  // Let the automatic older-mail load (and its refresh) settle first, then the next poll hits the outage.
  await expect.poll(()=>state.fetchCalls).toBeGreaterThanOrEqual(1);state.telemetryError=503;
  await expect(page.getByRole('alert')).toContainText('Synthetic telemetry outage.',{timeout:12000});
  await expect(page.getByText('Showing last known data.',{exact:false})).toBeVisible();await expect(page.getByRole('article',{name:'Synthetic email 0',exact:true}).getByRole('button',{name:'Confirm'})).toBeDisabled();
});

test('email action buttons wrap inside the card when space is tight (browser zoom)',async({page})=>{
  await page.setViewportSize({width:1100,height:900});await setup(page);
  await expect(page.locator('.dashboard.booting')).toHaveCount(0,{timeout:5000});
  const overflowing=await page.evaluate(()=>{let count=0;for(const card of document.querySelectorAll('.email-card')){const box=card.getBoundingClientRect();for(const button of card.querySelectorAll('.email-actions .button')){const r=button.getBoundingClientRect();if(r.right>box.right+1||r.left<box.left-1)count++;}}return count;});
  expect(overflowing).toBe(0);
  await expect(page.getByRole('article',{name:'Synthetic email 0',exact:true}).getByRole('button',{name:'History'})).toBeVisible();
});
test('switching sections scrolls Action Center and Usage to their start, and Inbox back to the overview',async({page})=>{
  await page.emulateMedia({reducedMotion:'reduce'});  // instant scroll, so positions are exact
  await page.setViewportSize({width:1440,height:700});await setup(page);
  const below=async key=>page.evaluate(id=>{const header=document.querySelector('.dashboard-header').getBoundingClientRect().bottom;return {scrollY:window.scrollY,gap:document.getElementById(id).getBoundingClientRect().top-header};},'panel-'+key);
  await page.getByRole('tab',{name:'Action Center'}).click();
  await expect.poll(async()=>(await below('actions')).scrollY).toBeGreaterThan(0);
  // Wait for the position to settle (a slower machine can still be laying out the slim summary): it must end
  // just below the header, never under it.
  await expect.poll(async()=>{const {gap}=await below('actions');return gap>=0&&gap<40;},{timeout:5000}).toBe(true);
  await page.getByRole('tab',{name:'Usage'}).click();
  await expect(page.locator('.recharts-responsive-container')).toBeVisible();
  await expect.poll(async()=>(await below('usage')).gap).toBeLessThan(40);
  await page.getByRole('tab',{name:'Inbox'}).click();
  await expect.poll(()=>page.evaluate(()=>window.scrollY)).toBe(0);
  await expect(page.getByRole('region',{name:'Overview'})).toBeInViewport();
  // Arrow keys switch sections the same way.
  await page.getByRole('tab',{name:'Inbox'}).focus();await page.keyboard.press('ArrowRight');
  await expect(page.getByRole('tab',{name:'Money'})).toHaveAttribute('aria-selected','true');  // Money sits after Inbox
  await page.keyboard.press('ArrowRight');
  await expect(page.getByRole('tab',{name:'Action Center'})).toHaveAttribute('aria-selected','true');
  await expect.poll(async()=>(await below('actions')).scrollY).toBeGreaterThan(0);
  // A taller header (its tabs wrapped by other fonts, a larger font size or zoom) still never covers the
  // section: the room kept above it follows the header's real height. Found on GitHub's Linux runner,
  // where the header was 27 px taller than a fixed 88 px allowed for.
  await page.getByRole('tab',{name:'Inbox'}).click();
  await expect.poll(()=>page.evaluate(()=>window.scrollY)).toBe(0);
  await page.addStyleTag({content:'.dashboard-header{padding-bottom:60px !important}'});
  await page.getByRole('tab',{name:'Action Center'}).click();
  await expect.poll(async()=>{const {gap}=await below('actions');return gap>=0&&gap<40;},{timeout:5000}).toBe(true);
});
test('a rejected Google login asks to sign in again and says why',async({page})=>{
  const state=await setup(page);
  state.connected=false;state.workerError='gmail_unavailable';
  await page.reload();
  const renew=page.getByRole('alert').filter({hasText:'Google sign-in needs renewing'});
  await expect(renew).toBeVisible();
  await expect(renew).toContainText('Click Connect Google to sign in again');
  await expect(page.getByRole('button',{name:/Connect Google/}).first()).toBeVisible();
  // Saved mail stays readable; anything that changes it is disabled.
  await expect(renew).toContainText('browse your saved mail and actions (read-only)');
  const card=page.getByRole('article',{name:'Synthetic email 0',exact:true});
  await expect(card).toBeVisible();
  await expect(card.getByRole('button',{name:'History'})).toBeEnabled();
  await card.getByRole('button',{name:'History'}).click();
  await expect(card.getByRole('heading',{name:'Feedback'})).toBeVisible();
  await expect(card.getByRole('button',{name:/(Edit|Set) label/})).toBeDisabled();
  await expect(page.getByRole('button',{name:/Sync new messages/})).toBeDisabled();
  // A deliberate disconnect keeps the plain message.
  state.workerError=null;
  await page.reload();
  await expect(page.getByText('Google is disconnected')).toBeVisible();
  await expect(page.getByText('Google sign-in needs renewing')).toHaveCount(0);
});

test('service alerts: restarting, warning before shutdown, then recovered',async({page})=>{
  test.setTimeout(45000);
  // The supervisor file (served by the dashboard server) drives these alerts.
  let supervisor={schema:1,services:{api:{state:'running',restarts:0},worker:{state:'running',restarts:0}},shutdown_in_seconds:null,message:null};
  await setup(page);
  await page.route('**/mailmind-supervisor.json',route=>route.fulfill({status:200,contentType:'application/json',body:JSON.stringify(supervisor)}));
  const email=page.getByRole('article',{name:'Synthetic email 0',exact:true});
  await expect(email).toBeVisible();
  supervisor={...supervisor,services:{...supervisor.services,worker:{state:'restarting',restarts:2,retry_in_seconds:4,last_exit_code:1}}};
  const restarting=page.getByRole('status').filter({hasText:'Restarting a MailMind service'});
  await expect(restarting).toBeVisible({timeout:6000});
  await expect(restarting).toContainText('Restarting the inbox worker in 4 s · restart 2');
  supervisor={...supervisor,services:{...supervisor.services,worker:{state:'crash_loop',restarts:5,retry_in_seconds:16,last_exit_code:1}},
    shutdown_in_seconds:42,message:"MailMind's worker keeps failing right after it starts (exit code 1, 5 times in a row)."};
  const warning=page.getByRole('status').filter({hasText:'MailMind may need to stop'});
  await expect(warning).toBeVisible({timeout:6000});
  await expect(warning).toContainText('exit code 1, 5 times in a row');
  await expect(warning).toContainText('Shutting down in 42 s unless it recovers');
  await expect(email).toBeVisible();   // informed first; nothing disappears
  supervisor={...supervisor,services:{...supervisor.services,worker:{state:'running',restarts:5,retry_in_seconds:null}},shutdown_in_seconds:null,message:null};
  await expect(page.getByRole('status').filter({hasText:'Everything is running again'})).toBeVisible({timeout:6000});
  await expect(warning).toHaveCount(0);
});

test('connectivity alerts: offline, back online, and Gmail unreachable',async({page,context})=>{
  test.setTimeout(45000);
  const state=await setup(page);
  await expect(page.getByRole('status').filter({hasText:"You're offline"})).toHaveCount(0);
  await context.setOffline(true);
  const offline=page.getByRole('status').filter({hasText:"You're offline"});
  await expect(offline).toBeVisible();
  await expect(offline).toContainText('Your saved mail is still here');
  await expect(offline).toContainText('No need to reconnect Google');
  // No blank screen and no login prompt: the saved mail stays.
  await expect(page.getByRole('article',{name:'Synthetic email 0',exact:true})).toBeVisible();
  await expect(page.getByText('Google is disconnected')).toHaveCount(0);
  await context.setOffline(false);
  await expect(page.getByRole('status').filter({hasText:"You're back online"})).toBeVisible();
  await expect(offline).toHaveCount(0);
  await expect(page.getByRole('status').filter({hasText:"You're back online"})).toHaveCount(0,{timeout:8000});
  // Device online, but the worker's Gmail checks are failing.
  state.workerError='network_unavailable';
  const gmail=page.getByRole('status').filter({hasText:"Can't reach Gmail"});
  await expect(gmail).toBeVisible({timeout:12000});
  await expect(gmail).toContainText("You're still connected");
  await expect(gmail).toContainText(/Retrying in \d+ s · 3 checks failed/);   // exponential backoff countdown
  await expect(page.getByRole('article',{name:'Synthetic email 0',exact:true})).toBeVisible();
  state.workerError=null;
  await expect(page.getByRole('status').filter({hasText:"You're back online"})).toBeVisible({timeout:12000});
});
test('desktop layout keeps all lanes readable without overflow',async({page})=>{
  await page.setViewportSize({width:1440,height:1000});await setup(page);
  await expect.poll(()=>page.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth)).toBe(true);
  await page.locator('.board').scrollIntoViewIfNeeded();
  await page.screenshot({path:'../docs/phase6-desktop.png',fullPage:false});
});


test('synthetic model readiness keeps its evaluation limitation visible',async({page})=>{
  const state=await setup(page);state.localReady=true;state.evaluationScope='synthetic_benchmark_only';
  await page.getByLabel('Search sender, subject, body, or meaning').fill('Synthetic');
  await expect(page.getByText('Showing text and meaning-based matches.')).toBeVisible();
  await page.getByRole('button',{name:'Systems healthy'}).click();
  await expect(page.getByText('Loaded · synthetic benchmark only',{exact:false})).toBeVisible();
});


test('local-only mode disables cloud, inbox checks and Google sign-in controls',async({page})=>{
  const state=await setup(page);state.localOnly=true;
  await page.getByLabel('Search sender, subject, body, or meaning').fill('Synthetic');await expect(page.getByText('Showing text and meaning-based matches.')).toBeVisible();
  await page.getByRole('button',{name:'Systems healthy'}).click();
  await expect(page.getByText('Local-only mode is active. Cloud, Gmail and external alerts are disabled.',{exact:false})).toBeVisible();
  await expect(page.getByRole('button',{name:'Sync new messages'})).toBeDisabled();
  await page.getByRole('button',{name:'Account options'}).click();await expect(page.getByRole('button',{name:'Switch Google account'})).toBeDisabled();
  for(const provider of ['Gemini:','Groq:'])await expect(page.locator('.health-grid p').filter({hasText:provider})).toContainText('Disabled');
});
test('overview, card badges and the daily brief share the dashboard design',async({page})=>{
  await page.setViewportSize({width:1440,height:900});const state=await setup(page);
  // Ten cards (scam checks and Money on): two rows of five.
  await expect.poll(()=>page.evaluate(()=>getComputedStyle(document.querySelector('.overview-grid')).gridTemplateColumns.split(' ').length)).toBe(5);
  // Every category pill sits inside its card and fits its label.
  const badges=await page.evaluate(()=>[...document.querySelectorAll('.email-card')].map(card=>{const badge=card.querySelector('.category-badge');return badge?{inside:badge.getBoundingClientRect().right<=card.getBoundingClientRect().right+0.5,fits:badge.scrollWidth<=badge.clientWidth+1}:null;}).filter(Boolean));
  expect(badges.length).toBeGreaterThan(0);
  expect(badges.every(item=>item.inside&&item.fits)).toBe(true);
  // The brief is framed like every other panel.
  expect(await page.evaluate(()=>parseFloat(getComputedStyle(document.querySelector('.daily-brief')).paddingLeft))).toBeGreaterThanOrEqual(16);
  // A fallback brief lists items as rows that open their email.
  state.brief={brief_id:5,brief_date:'2026-09-18',status:'fallback',brief:{mode:'fallback',reason:'provider_quota',sections:[{title:'Overdue',sentences:[{text:'Send the form (overdue, 17 Sep 17:00).',citations:[],ref:'action:7',title:'Send the form',detail:'overdue',when:'17 Sep 17:00',email_id:'synthetic-0',message_id:null}]}],proposals:[],counts:{}},trace:[],total_tokens:0,latency_ms:5,error_code:null,created_at:'2026-09-18T12:00:00Z',updated_at:'2026-09-18T12:00:00Z'};
  await page.reload();
  const brief=page.getByRole('region',{name:'Daily brief'});
  await expect(brief.getByText('Plain summary',{exact:true})).toBeVisible();
  await expect(brief.locator('.brief-item strong')).toHaveText('Send the form');
  await expect(brief.locator('.brief-item span')).toHaveText('overdue · 17 Sep 17:00');
  await brief.getByRole('button',{name:'Open'}).click();
  await expect(page.getByRole('dialog')).toBeVisible();
});
test('an AI limit shows a calm alert with the wait and a Retry all button',async({page})=>{
  const state=await setup(page);
  state.ai={state:'limited',reason:'quota',waiting:10,retry_in_seconds:109};
  await page.reload();
  const alert=page.locator('.connectivity-banner');
  await expect(alert.getByText('AI free-tier limit reached')).toBeVisible();
  await expect(alert.getByText(/10 emails waiting · Next try in 2 min/)).toBeVisible();
  await alert.getByRole('button',{name:'Retry all now'}).click();
  await expect(alert.getByText('11 email(s) and 14 download(s) will be retried.')).toBeVisible();
  expect(state.retryAll).toBe(1);
  state.ai={state:'ok',reason:null,waiting:0,retry_in_seconds:null};
  await expect(page.getByText('AI is sorting mail again')).toBeVisible({timeout:15000});
});
test('every section, popover and dialog fits phones, tablets and laptops',async({page})=>{
  test.setTimeout(240000);
  await page.emulateMedia({reducedMotion:'reduce'});await page.setViewportSize({width:1366,height:768});await setup(page);
  const fits=()=>page.evaluate(()=>document.documentElement.scrollWidth<=document.documentElement.clientWidth);
  const onScreen=selector=>page.evaluate(selector=>{const box=document.querySelector(selector).getBoundingClientRect();return box.left>=0&&box.right<=document.documentElement.clientWidth;},selector);
  const views=page.locator('#panel-money .money-views');
  for(const [width,height] of [[320,568],[667,375],[768,1024],[1366,768]]){
    const size=width+'x'+height;
    await page.setViewportSize({width,height});await page.evaluate(()=>window.scrollTo(0,0));
    // Every section's tab can be seen and pressed, none hidden off the edge.
    for(const tab of await page.getByRole('tab').all()){await expect(tab).toBeInViewport({ratio:1});}
    // Both header popovers open over the page and stay on screen (the health button also has a name when its text is hidden).
    for(const [button,popover] of [[page.getByRole('button',{name:'Systems healthy'}),'.health-popover'],[page.getByRole('button',{name:'Account options'}),'.account-popover']]){
      await button.click();
      await expect.poll(()=>onScreen(popover),{message:size+' '+popover}).toBe(true);
      const covered=await page.evaluate(selector=>{const box=document.querySelector(selector).getBoundingClientRect();const top=document.elementFromPoint(box.left+box.width/2,box.top+24);return !document.querySelector(selector).contains(top);},popover);
      expect(covered,size+' '+popover+' is drawn over the page').toBe(false);
      await page.keyboard.press('Escape');
      if(await page.locator(popover).count())await button.click();
      await expect(page.locator(popover)).toHaveCount(0);
    }
    for(const name of ['Inbox','Action Center','Usage','Ask','Follow-ups']){await page.getByRole('tab',{name}).click();await expect.poll(fits,{message:size+' '+name}).toBe(true);}
    await page.getByRole('tab',{name:'Money'}).click();
    for(const name of ['Overview','Transactions','Subscriptions','Investments','Plan ahead']){await views.getByRole('button',{name}).click();await expect.poll(fits,{message:size+' Money '+name}).toBe(true);}
    // An opened values table scrolls inside its card instead of widening the page.
    await views.getByRole('button',{name:'Overview'}).click();
    const values=page.locator('#panel-money details.chart-table').first();
    if(!await values.evaluate(node=>node.open))await values.locator('summary').click();
    await expect.poll(fits,{message:size+' chart values'}).toBe(true);
  }
});
