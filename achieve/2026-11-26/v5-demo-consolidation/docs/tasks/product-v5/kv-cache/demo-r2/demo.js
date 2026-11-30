(() => {
  "use strict";
  const data=JSON.parse(document.getElementById("demo-data").textContent);
  const cfg=data.configs, hot=data.hot, capacities=[.25,.5,1,2,4,8];
  const $=s=>document.querySelector(s), $$=s=>[...document.querySelectorAll(s)];
  const number=new Intl.NumberFormat("zh-CN");
  const fmt=v=>number.format(v), pct=v=>(100*v).toFixed(1)+"%";
  const state={page:"data",capacity:1,ttl:"120 秒",sort:"reuse"};
  const hidden={eviction:new Set(),retention:new Set()};
  const palette=["#3468e8","#078777","#8b64cd","#a86b13"];
  const titles={
    data:["KV cache 数据分析","按模型服务 × MA实例，查看生命周期、复用间隔与热点内容","KV 数据分析"],
    eviction:["KV cache 驱逐策略","比较同一实例、不同容量下的策略命中率","KV 驱逐策略"],
    retention:["KV cache 驻留策略","固定驱逐规则，比较不同驻留时长与容量的关系","KV 驻留策略"]
  };
  const svgNS="http://www.w3.org/2000/svg";
  function element(tag,attrs={},text){
    const e=document.createElementNS(svgNS,tag);
    for(const [k,v] of Object.entries(attrs))e.setAttribute(k,String(v));
    if(text!==undefined)e.textContent=text;
    return e;
  }
  function htmlElement(tag,className,text){
    const e=document.createElement(tag);
    if(className)e.className=className;
    if(text!==undefined)e.textContent=text;
    return e;
  }
  function drawPlot(container,key,customRows){
    if(!container || container.closest("[hidden]"))return;
    const c=cfg[key], isCurve=key==="eviction"||key==="retention",isTrend=key==="hot";
    const raw=customRows||c.rows;
    const series=isCurve?[...new Set(raw.map(r=>r[1]))]:["分布"];
    const shown=series.filter(s=>!hidden[key]?.has(s));
    const rows=isCurve?raw:raw.map(r=>[r[0],"分布",r[1],r[2],r[3]]);
    const xValues=[...new Set(rows.map(r=>r[0]))];
    const width=Math.max(240,container.clientWidth-14),height=container.clientHeight||275;
    const margin={left:57,right:24,top:20,bottom:52};
    const pw=width-margin.left-margin.right,ph=height-margin.top-margin.bottom;
    const yMax=isTrend?Math.max(50,Math.ceil(Math.max(...raw.map(r=>r[1]))/50)*50):1;
    const yPos=v=>margin.top+ph*(1-v/yMax);
    const log=key==="reuse", xMax=isCurve?8:key==="life"?3600:isTrend?11:1800;
    const xPos=v=>{
      const ratio=log?Math.log(Number(v))/Math.log(xMax):isTrend?xValues.indexOf(v)/11:Number(v)/xMax;
      return margin.left+pw*ratio;
    };
    const svg=element("svg",{viewBox:"0 0 "+width+" "+height,role:"img","aria-label":c.title});
    svg.append(element("title",{},c.title+"；全部为示意数据。完整数值可通过查看数值按钮打开。"));
    for(let i=0;i<=5;i++){
      const v=yMax*i/5,y=yPos(v);
      svg.append(element("line",{x1:margin.left,y1:y,x2:width-margin.right,y2:y,stroke:"#edf1f6","stroke-width":1}));
      svg.append(element("text",{x:margin.left-10,y:y+4,"text-anchor":"end"},isTrend?Math.round(v):Math.round(v*100)+"%"));
    }
    const xticks=isCurve?(width<500?[0,2,4,8]:[0,1,2,4,6,8]):log?(width<500?[1,10,120,1800]:[1,5,30,120,600,1800]):key==="life"?(width<500?[0,1200,2400,3600]:[0,600,1200,1800,2400,3000,3600]):xValues.filter((_,i)=>i%(width<550?3:1)===0||i===11);
    for(const v of xticks){
      const x=xPos(v);
      const label=key==="life"?String(Number(v)/60):String(v);
      svg.append(element("text",{x,y:height-30,"text-anchor":x>width-40?"end":x<margin.left+4?"start":"middle"},label));
    }
    const xLabel=isCurve?"KV 容量（百万 Token）":log?"复用间隔（秒，对数）":key==="life"?"观测活跃跨度（分钟）":"北京时间 · 每 5 分钟";
    svg.append(element("text",{x:margin.left+pw/2,y:height-8,"text-anchor":"middle",class:"kv-axis-label"},xLabel));
    svg.append(element("text",{transform:"translate(15 "+(margin.top+ph/2)+") rotate(-90)","text-anchor":"middle",class:"kv-axis-label"},isTrend?"复用次数":isCurve?"Token 命中率":"累计占比"));
    if(isCurve){
      const x=xPos(state.capacity);
      svg.append(element("line",{x1:x,y1:margin.top,x2:x,y2:margin.top+ph,stroke:"#b8c5d9","stroke-dasharray":"3 4","stroke-width":1}));
    }
    series.forEach((s,index)=>{
      if(!shown.includes(s))return;
      const lineRows=rows.filter(r=>r[1]===s),isIdeal=s==="无限容量参照";
      const color=isIdeal?"#94a0b1":palette[index%palette.length];
      const points=lineRows.map(r=>[xPos(r[0]),yPos(r[2])]);
      const pathData=points.map((p,i)=>(i?"L":"M")+p[0].toFixed(2)+","+p[1].toFixed(2)).join(" ");
      const attrs={d:pathData,fill:"none",stroke:color,"stroke-width":isIdeal?1.7:2.3,"stroke-linecap":"round","stroke-linejoin":"round"};
      if(isIdeal)attrs["stroke-dasharray"]="6 5";
      svg.append(element("path",attrs));
      if(!isIdeal)lineRows.forEach(r=>svg.append(element("circle",{cx:xPos(r[0]),cy:yPos(r[2]),r:isCurve&&r[0]===state.capacity?4.5:3,fill:"#fff",stroke:color,"stroke-width":1.7})));
    });
    const tooltip=htmlElement("div","kv-tooltip");tooltip.hidden=true;
    container.replaceChildren(svg,tooltip);
    const nearest=(clientX)=>{
      const box=svg.getBoundingClientRect(),local=(clientX-box.left)*width/box.width;
      return xValues.reduce((a,b)=>Math.abs(xPos(a)-local)<=Math.abs(xPos(b)-local)?a:b);
    };
    function showTooltip(event){
      const x=nearest(event.clientX),matches=rows.filter(r=>r[0]===x&&shown.includes(r[1]));
      tooltip.replaceChildren(htmlElement("h4","",isCurve?"容量 "+x+"M Token":isTrend?x:key==="life"?"活跃跨度 "+fmt(x)+" 秒":"复用间隔 "+fmt(x)+" 秒"));
      for(const r of matches){
        const row=htmlElement("div","kv-tooltip-row");
        row.append(htmlElement("span","",isCurve?r[1]:isTrend?"复用次数":"累计比例"),htmlElement("b","",isTrend?fmt(r[2]):pct(r[2])));
        tooltip.append(row);
        if(!isTrend)tooltip.append(htmlElement("div","kv-tip-base",isCurve?fmt(r[3])+" / "+fmt(r[4])+" Token":fmt(r[3])+" / "+fmt(r[4])+(key==="life"?" 个块":" 个事件")));
      }
      tooltip.hidden=false;
      const bounds=container.getBoundingClientRect();
      tooltip.style.left=Math.min(Math.max(5,event.clientX-bounds.left+14),Math.max(5,container.clientWidth-tooltip.offsetWidth-8))+"px";
      tooltip.style.top=Math.max(5,Math.min(event.clientY-bounds.top+12,container.clientHeight-tooltip.offsetHeight-5))+"px";
    }
    svg.addEventListener("pointermove",showTooltip);
    svg.addEventListener("pointerleave",()=>tooltip.hidden=true);
    svg.addEventListener("click",event=>{if(isCurve){state.capacity=Number(nearest(event.clientX));syncComparisons();renderCharts();}});
  }
  function drawLegend(key){
    const target=$("#legend-"+key),series=[...new Set(cfg[key].rows.map(r=>r[1]))];
    target.replaceChildren();
    series.forEach((name,i)=>{
      const button=htmlElement("button","",name);button.type="button";
      button.setAttribute("aria-pressed",String(!hidden[key].has(name)));
      const marker=htmlElement("span","kv-line-key"+(name==="无限容量参照"?" dashed":""));
      marker.style.setProperty("--series-color",name==="无限容量参照"?"#94a0b1":palette[i%palette.length]);
      marker.setAttribute("aria-hidden","true");button.prepend(marker);
      button.addEventListener("click",()=>{
        if(hidden[key].has(name))hidden[key].delete(name);
        else if(series.filter(s=>!hidden[key].has(s)).length>1)hidden[key].add(name);
        drawLegend(key);drawPlot($("#chart-"+key),key);
      });
      target.append(button);
    });
  }
  function renderCharts(){
    if(state.page==="data"){drawPlot($("#chart-reuse"),"reuse");drawPlot($("#chart-life"),"life");}
    else{drawLegend(state.page);drawPlot($("#chart-"+state.page),state.page);}
  }
  function metric(label,value,foot,highlight=false){
    const a=htmlElement("article","metric"+(highlight?" hit":""));
    a.append(htmlElement("div","metric-name",label),htmlElement("div","metric-value num",value),htmlElement("div","metric-foot",foot));
    return a;
  }
  function syncComparisons(){
    $$("[data-capacity]").forEach(s=>s.value=String(state.capacity));$("#ttl").value=state.ttl;
    const p=cfg.eviction.rows.filter(r=>r[0]===state.capacity&&r[1]!=="无限容量参照"),best=p.reduce((a,b)=>a[2]>=b[2]?a:b);
    $("#policy-summary-title").textContent="所选容量对照 · "+state.capacity+"M Token";
    $("#policy-summary").replaceChildren(...p.map(r=>metric(r[1]+" 命中率",pct(r[2]),fmt(r[3])+" / "+fmt(r[4])+" Token",r[1]===best[1])));
    $("#policy-insight").textContent="示例解读："+best[1]+" 在该容量点为 "+pct(best[2])+"，距无限容量参照还差 "+((.74-best[2])*100).toFixed(1)+" 个百分点。曲线展示比较方式，不代表实际策略收益。";
    const t=cfg.retention.rows.filter(r=>r[0]===state.capacity),base=t.find(r=>r[1]==="不设 TTL"),selected=t.find(r=>r[1]===state.ttl),delta=(selected[2]-base[2])*100;
    $("#ttl-summary-title").textContent="所选容量与时长 · "+state.capacity+"M Token / "+state.ttl;
    $("#ttl-summary").replaceChildren(metric("TTL "+state.ttl+" 命中率",pct(selected[2]),fmt(selected[3])+" / "+fmt(selected[4])+" Token"),metric("同容量 · 不设 TTL",pct(base[2]),"固定 LRU 驱逐规则",true),metric("相对不设 TTL",delta.toFixed(1)+" pp","百分点差值 · 同窗口、同分母"));
    $("#ttl-insight").textContent="示例解读：该条件下保留不设 TTL 命中量的 "+pct(selected[2]/base[2])+"。这用于判断时间限制的影响，不将到期回收直接解释为命中提升。";
  }
  function makeTable(headers,rows){
    const wrap=htmlElement("div","table-wrap"),table=htmlElement("table","kv-table"),head=document.createElement("thead"),body=document.createElement("tbody"),hr=document.createElement("tr");
    headers.forEach(h=>{const th=htmlElement("th","",h);th.scope="col";hr.append(th);});head.append(hr);
    rows.forEach(row=>{const tr=document.createElement("tr");row.forEach(v=>tr.append(htmlElement("td","",String(v))));body.append(tr);});
    table.append(head,body);wrap.append(table);return wrap;
  }
  const dialog=$("#modal");
  function modal(title,subtitle,nodes,wide=false){
    $("#modal-title").textContent=title;$("#modal-subtitle").textContent=subtitle;
    $("#modal-body").replaceChildren(...nodes);dialog.style.width=wide?"min(1120px, calc(100vw - 40px))":"min(820px, calc(100vw - 40px))";
    if(!dialog.open)dialog.showModal();
  }
  function tableModal(key){
    const c=cfg[key],curve=key==="eviction"||key==="retention";
    const rows=curve?c.rows.map(r=>[r[0]+"M",r[1],pct(r[2]),fmt(r[3]),fmt(r[4])]):c.rows.map(r=>[fmt(r[0]),pct(r[1]),fmt(r[2]),fmt(r[3])]);
    modal(c.title+" · 数值","人工示意数据；比例与分子／分母使用同一份数据",[
      makeTable(curve?["容量 / Token",key==="eviction"?"策略":"TTL","命中率","命中 Token","输入 Token"]:[key==="reuse"?"间隔 / 秒":"跨度 / 秒","累计比例","累计数量","总数"],rows)
    ],curve);
  }
  function showHot(h){
    const stats=htmlElement("div","kv-detail-metrics");
    for(const [name,v] of [["前缀 Token",fmt(h.tokens)],["复用次数",fmt(h.reuse)],["来源 APPID",h.appid]]){
      const cell=document.createElement("div");cell.append(htmlElement("small","",name),htmlElement("strong","",v));stats.append(cell);
    }
    const tabs=htmlElement("div","kv-detail-tabs"),pre=htmlElement("pre","kv-content",h.excerpt);
    for(const [key,label] of [["excerpt","前缀内容"],["json","请求 JSON 节选"]]){
      const b=htmlElement("button","btn sm",label);b.type="button";b.setAttribute("aria-pressed",String(key==="excerpt"));
      b.onclick=()=>{[...tabs.children].forEach(x=>x.setAttribute("aria-pressed",String(x===b)));pre.textContent=key==="excerpt"?h.excerpt:JSON.stringify({model:"demo-model-64k",messages:[{role:"system",content:h.excerpt}],temperature:.1},null,2);};
      tabs.append(b);
    }
    const chart=htmlElement("div","kv-plot"),heading=htmlElement("h3","","复用次数随时间变化");
    modal("热点详情 · "+h.name,"示例来源 "+h.hash,[stats,tabs,pre,htmlElement("p","kv-dialog-note","原文为内容节选；Token 数表示完整示例前缀。hash_id 是来源请求标识，不是 KV 块列表。"),heading,chart],true);
    requestAnimationFrame(()=>drawPlot(chart,"hot",cfg.hot.rows.map((r,i)=>[r[0],h.trend[i]])));
  }
  function renderHotTable(){
    const sorted=[...hot].sort((a,b)=>b[state.sort]-a[state.sort]);
    $("#hot-rows").replaceChildren();
    sorted.forEach((h,i)=>{
      const row=document.createElement("tr"),name=document.createElement("td");
      name.append(htmlElement("span","kv-prefix-name",h.name),htmlElement("span","kv-prefix-note","前缀标识 demo-prefix-"+h.id));
      row.append(htmlElement("td","num",String(i+1)),name,htmlElement("td","mono",h.appid),htmlElement("td","right num",fmt(h.tokens)),htmlElement("td","right num",fmt(h.reuse)));
      const action=document.createElement("td"),b=htmlElement("button","kv-link","查看热点");b.type="button";b.setAttribute("aria-label","查看热点 "+h.name);b.onclick=()=>showHot(h);action.append(b);row.append(action);$("#hot-rows").append(row);
    });
  }
  function infoArticle(title,text,link){
    const a=document.createElement("article");a.append(htmlElement("h3","",title),htmlElement("p","",text));
    if(link){const p=document.createElement("p"),anchor=htmlElement("a","","查看原始资料 ↗");anchor.href=link;anchor.target="_blank";anchor.rel="noopener";p.append(anchor);a.append(p);}return a;
  }
  function sources(){
    const list=htmlElement("div","kv-info-list");
    if(state.page==="data"){
      list.append(infoArticle("KVCache Cache in the Wild","复用时间分布与使用生命周期；本页采用分析方法，不套用论文阈值。","https://arxiv.org/html/2506.02634v1"),infoArticle("Tair Optimizer","热点前缀与生命周期分析。TokenScope 通过原始 request_input 关联内容；MA 字段不直接提供真实驱逐事件。","https://github.com/alibaba/tair-kvcache/tree/d68fa5a6c52be3b03b5133e6c2703667bb2992b4/kv_cache_manager/optimizer"));
    } else if(state.page==="eviction"){
      list.append(infoArticle("KVCache.AI Lab","多策略容量—命中曲线、参照水平与点位比较。保留 Token 命中口径，不采用加速换算和预热规则。","https://kvcache.ai/tools/kv-cache-hit-rate-simulator/"));
    } else {
      list.append(infoArticle("Tair TTL","硬 TTL 到期失效；容量不足时以 LRU 驱逐兜底。","https://github.com/alibaba/tair-kvcache/blob/d68fa5a6c52be3b03b5133e6c2703667bb2992b4/kv_cache_manager/optimizer/eviction_policy/ttl.cc"),infoArticle("NVIDIA retention policy","后续热点保护策略参考：到期恢复普通优先级，与硬 TTL 语义不同。","https://github.com/NVIDIA/TensorRT-LLM/blob/ed23bdee43561581ab0c2fb31574aba1bc4c3d05/docs/source/features/kvcache.md#retention-policy"));
    }
    modal(titles[state.page][2]+" · 业界参考","按当前页面组织，展示方案仍可增删",[list]);
  }
  function scope(){
    const list=htmlElement("div","kv-info-list");
    list.append(infoArticle("先选实例，再做深入分析","对同规格 24 个 UUID 做轻量流量概览，随机选定 demo-ma-07。当前示例没有明显流量离群，不追加异常 UUID。"),infoArticle("保留完整请求序列","选定实例在 10:00—11:00 的 3,600 条请求全部参与。输入 24,000,000 Token，输出 2,160,000 Token；不按请求随机抽样。"),infoArticle("统一空缓存起点","无额外预热文件、不丢弃窗口前半段。三个页面共用同一实例与窗口；切页只查看结果，不启动分析。"));
    modal("分析范围","示例运行 kv-demo-20261125-01",[list]);
  }
  function method(){
    const list=htmlElement("div","kv-info-list");
    list.append(infoArticle("命中率","现场观测＝Σ cached_tokens / Σ prompt_tokens；仿真＝Σ可复用连续前缀 Token / Σ输入 Token。现场缓存可能来自窗口前，不能直接以差值归因。"),infoArticle("生命周期与复用间隔","生命周期页展示窗口内首次至末次访问跨度；CDF 单列没有复用的块。没有物理事件时，不将其称为真实 HBM／DRAM／SSD 驻留。"),infoArticle("容量与TTL","容量使用可复用 KV Token 预算，未换算物理字节。驻留页固定 LRU＋访问续期硬TTL，所有策略从空状态计量。"),infoArticle("DEMO 数据","全部数字、曲线、实例标识与原文为人工示意，仅用于产品展示评审，不是现场分析或仿真跑分。"));
    modal("指标口径","本线仅第一梯队 KV cache hit 分析",[list]);
  }
  function openResults(){
    const note=htmlElement("p","kv-dialog-note","沿用已验收前端“打开运行”的选择方式；此处仅提供独立 DEMO 的示例结果。");
    const item=htmlElement("button","kv-readonly");item.type="button";item.append(htmlElement("b","","示例模型服务 · 64K × demo-ma-07"),htmlElement("span","","kv-demo-20261125-01 · 2026/11/24 10:00—11:00 · 已完成"),htmlElement("span","","3,600 条请求 · 无预热 · 无异常 UUID 追加"));
    item.onclick=()=>{dialog.close();notify("已打开示例结果，三个页面共享该实例与时间窗。");};
    modal("打开分析结果","读取已有成果",[note,item]);
  }
  let toastTimer;
  function notify(text){clearTimeout(toastTimer);$("#toast").textContent=text;$("#toast").hidden=false;toastTimer=setTimeout(()=>$("#toast").hidden=true,4500);}
  function exportExample(){
    const payload={kind:"synthetic-ui-demo",version:"R2",page:state.page,instance_uuid:"demo-ma-07",no_warmup:true,scope:"2026-11-24 10:00—11:00 Asia/Shanghai",capacity_m_tokens:state.capacity,ttl:state.ttl,data:state.page==="data"?{hotspots:hot,reuse:cfg.reuse,life:cfg.life}:cfg[state.page]};
    const blob=new Blob([JSON.stringify(payload,null,2)],{type:"application/json;charset=utf-8"}),url=URL.createObjectURL(blob),a=document.createElement("a");
    a.href=url;a.download="TokenScope_KV_DEMO_R2_"+state.page+".json";a.click();setTimeout(()=>URL.revokeObjectURL(url),1000);notify("已导出人工示例数据。");
  }
  function route(){
    const page=location.hash.replace("#/kv/","");
    state.page=Object.hasOwn(titles,page)?page:"data";
    $$("[data-nav]").forEach(a=>{if(a.dataset.nav===state.page)a.setAttribute("aria-current","page");else a.removeAttribute("aria-current");});
    for(const p of Object.keys(titles))$("#page-"+p).hidden=p!==state.page;
    $("#page-title").textContent=titles[state.page][0];$("#page-description").textContent=titles[state.page][1];$("#crumb").textContent=titles[state.page][2];
    document.title="TokenScope · "+titles[state.page][2]+" · DEMO R2";
    syncComparisons();requestAnimationFrame(renderCharts);window.scrollTo({top:0,behavior:"instant"});
  }
  $$("[data-capacity]").forEach(s=>{
    capacities.forEach(v=>{const o=document.createElement("option");o.value=String(v);o.textContent=v+"M Token";s.append(o);});
    s.onchange=()=>{state.capacity=Number(s.value);syncComparisons();renderCharts();};
  });
  $("#ttl").onchange=e=>{state.ttl=e.target.value;syncComparisons();};
  $("#hot-sort").onchange=e=>{state.sort=e.target.value;renderHotTable();};
  $$("[data-table]").forEach(b=>b.onclick=()=>tableModal(b.dataset.table));
  $("#modal-close").onclick=()=>dialog.close();
  $("#scope-button").onclick=scope;$("#sources-button").onclick=sources;$("#method-button").onclick=method;
  $("#results-button").onclick=openResults;$("#export-button").onclick=exportExample;
  window.addEventListener("hashchange",route);
  let resizeFrame;
  new ResizeObserver(()=>{cancelAnimationFrame(resizeFrame);resizeFrame=requestAnimationFrame(renderCharts);}).observe($("#main"));
  renderHotTable();route();
})();
