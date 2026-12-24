const ExplainExperiments = (() => {
  'use strict';
  const definitions = {
    scale_gauge: {
      controls:{r:['Initial ratio',.0001,1,.0001],u:['Initial map mean',.001,10,.001],alpha:['Scale factor',.25,4,.05],M:['Anchor target',.001,10,.001]},
      axis:['Scale factor','Map mean'], series:['Scaled mean','Anchor target'], selected:'alpha',
      caveat:'Illustrative dimensionless values. Fixing the scale of a representation does not prove physical uniqueness.',
      presets:{'Exact anchor':params=>params.u/params.M},
      sample:(alpha,params)=>[params.u/alpha,params.M],
      outputs:({r,u,alpha})=>({'Scaled ratio':alpha*r,'Scaled mean':u/alpha,'Initial attenuation':r*u,'Transformed attenuation':(alpha*r)*(u/alpha)})
    },
    ctf_null:{
      controls:{Fr:['Fresnel number',.001,.1,.001],f:['Frequency (cycles/pixel)',0,.5,.0005],r:['Attenuation / phase',.001,.05,.001],t:['Perturbation magnitude',0,.03,.001]},
      axis:['Frequency (cycles/pixel)','Transfer coefficient'],series:['Sine','Cosine'],selected:'f',
      caveat:'Illustrative Fourier coefficients in the linearized model, not image reconstruction errors. A joint null direction exists at every frequency. Absolute values below 1e-12 display as zero.',
      presets:{'DC':()=>0,'Equal transfer':({Fr})=>Math.sqrt(Fr)/2,'Phase zero':({Fr})=>Math.sqrt(Fr),'Attenuation zero':({Fr})=>Math.sqrt(Fr/2)},
      sample:(frequency,{Fr})=>[Math.sin(Math.PI*frequency**2/Fr),Math.cos(Math.PI*frequency**2/Fr)],
      outputs:({Fr,f,r,t})=>{
        const [sine,cosine]=definitions.ctf_null.sample(f,{Fr});
        const phase=cosine*t, attenuation=sine*t, before=2*sine-2*cosine*r;
        const after=2*sine*(1+phase)-2*cosine*(r+attenuation);
        return {'Chi / pi':f*f/Fr,Sine:sine,Cosine:cosine,'Signed phase change (%)':100*phase,'Signed attenuation change (%)':100*attenuation/r,'Original contrast':before,'Perturbed contrast':after,'Contrast change':after-before};
      }
    },
    flat_field:{
      controls:{epsilon_F:['Normalization error (fraction)',-.99,1,.001],A_true:['True attenuation',0,1,.001],M:['Mean phase magnitude',0,10,.001]},
      axis:['Normalization error (fraction)','Attenuation'],series:['Apparent','True'],selected:'epsilon_F',
      caveat:'Uniform multiplicative normalization model. Ratio bias assumes unchanged phase and an exact anchor. This illustration does not diagnose contamination.',
      sample:(error,params)=>[params.A_true+Math.log1p(error)/2,params.A_true],
      outputs:({epsilon_F,A_true,M})=>{
        const offset=Math.log1p(epsilon_F)/2;
        return {'Artificial attenuation':offset,'Apparent attenuation':A_true+offset,'Relative error (%)':A_true>0?100*offset/A_true:null,'Ratio bias':M>0?offset/M:null};
      }
    }
  };
  function valid(spec,params) {
    return Object.entries(spec.controls).every(([key,[,min,max]])=>Number.isFinite(params[key]) && params[key]>=min && params[key]<=max);
  }
  function mount(section,item,storageKey) {
    const spec=definitions[item.template]; if (!spec || !valid(spec,item.parameters)) return;
    const params={...item.parameters}, inputs={}, presets=[];
    try {const saved=JSON.parse(sessionStorage.getItem(storageKey));if (saved && valid(spec,saved)) for (const key of Object.keys(params)) params[key]=saved[key];} catch {}
    function append(parent,tag,text) {const node=document.createElement(tag);if (text!==undefined) node.textContent=text;parent.append(node);return node;}
    const controls=append(section,'fieldset');append(controls,'legend','Experiment parameters');
    const actions=append(section,'div'), results=append(section,'dl'), warning=append(section,'p');warning.setAttribute('role','status');
    const figure=append(section,'figure'), caption=append(figure,'figcaption');
    const svg=document.createElementNS('http://www.w3.org/2000/svg','svg');figure.append(svg);svg.setAttribute('viewBox','0 0 360 128');svg.setAttribute('role','img');svg.setAttribute('aria-label',`${spec.axis[1]} versus ${spec.axis[0]}`);
    const tip=append(figure,'output');append(section,'p',spec.caveat);
    function button(label,command) {const node=append(actions,'button',label);node.type='button';node.onclick=command;return node;}
    let rows=[],frame=0;
    const queue=()=>{if (!frame) frame=requestAnimationFrame(()=>{frame=0;update();});};
    for (const [key,[name,min,max,step]] of Object.entries(spec.controls)) {
      const label=append(controls,'label',`${name} [${min}, ${max}]`), range=document.createElement('input'), numeric=document.createElement('input');
      label.append(numeric);controls.append(range);numeric.type='number';range.type='range';range.setAttribute('aria-label',`${name} slider`);
      for (const input of [range,numeric]) {input.min=min;input.max=max;input.step=input===range?step:'any';input.value=params[key];}
      inputs[key]=[range,numeric];
      for (const input of [range,numeric]) input.oninput=()=>{
        params[key]=input.valueAsNumber;
        if (input===range) numeric.value=params[key];else if (Number.isFinite(params[key])) range.value=params[key];
        queue();
      };
    }
    function restore(values) {Object.assign(params,values);for (const [key,pair] of Object.entries(inputs)) for (const input of pair) input.value=params[key];update();}
    for (const [name,value] of Object.entries(spec.presets||{})) presets.push([button(name,()=>restore({[spec.selected]:value(params)})),value]);
    button('Reset parameters',()=>restore(item.parameters));
    const download=button('Export samples (CSV)',()=>{
      if (!valid(spec,params)) return;
      update();const csv=[[spec.axis[0],...spec.series],...rows].map(row=>row.join(',')).join('\n');
      const url=URL.createObjectURL(new Blob([csv],{type:'text/csv'}));const link=document.createElement('a');link.href=url;link.download=`${item.template}.csv`;link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);
    });
    const format=value=>value===null?'Undefined (zero denominator)':item.template==='ctf_null' && Math.abs(value)<1e-12?'0':String(Number(value.toPrecision(10)));
    svg.onpointermove=event=>{
      if (!rows.length) return;const rect=svg.getBoundingClientRect();const index=Math.max(0,Math.min(rows.length-1,Math.round(((event.clientX-rect.left)/rect.width*360-8)/344*(rows.length-1))));
      tip.textContent=rows[index].map((value,column)=>`${[spec.axis[0],...spec.series][column]}: ${value}`).join(' · ');
    };
    function update() {
      const [,min,max]=spec.controls[spec.selected];results.replaceChildren();svg.replaceChildren();tip.textContent='';rows=[];
      const ok=valid(spec,params);download.disabled=!ok;
      for (const [node,value] of presets) node.disabled=!ok || !(value(params)>=min && value(params)<=max);
      figure.hidden=!ok;warning.textContent='';
      if (!ok) {warning.textContent='Enter a finite number within each displayed range.';return;}
      try {sessionStorage.setItem(storageKey,JSON.stringify(params));} catch {}
      const outputs=spec.outputs(params);
      for (const [name,value] of Object.entries(outputs)) {append(results,'dt',name);append(results,'dd',format(value));}
      if (outputs['Apparent attenuation']<0) warning.textContent='Negative apparent attenuation is incompatible with a non-negative attenuation constraint.';
      const intervals=item.template==='ctf_null'?Math.min(4096,Math.ceil(8/params.Fr)):256;
      for (let index=0;index<=intervals;index++) {const argument=index===intervals?max:min+(max-min)*index/intervals;rows.push([argument,...spec.sample(argument,params)]);}
      const low=Math.min(...rows.map(row=>Math.min(row[1],row[2]))),high=Math.max(...rows.map(row=>Math.max(row[1],row[2])));
      const horizontal=value=>8+(value-min)/(max-min)*344, vertical=value=>118-(value-low)/(high-low||1)*108;
      function line(points,dash) {const node=document.createElementNS(svg.namespaceURI,'polyline');node.setAttribute('points',points);node.setAttribute('stroke','currentColor');node.setAttribute('fill','none');if (dash) node.setAttribute('stroke-dasharray',dash);svg.append(node);}
      line('8,8 8,118 352,118');for (const column of [1,2]) line(rows.map(row=>`${horizontal(row[0])},${vertical(row[column])}`).join(' '),column===2?'4 3':'');
      const marker=horizontal(params[spec.selected]);line(`${marker},8 ${marker},118`,'1 2');
      caption.textContent=`${spec.axis[1]} [${format(low)}, ${format(high)}] versus ${spec.axis[0]} [${min}, ${max}]. Solid: ${spec.series[0]}; dashed: ${spec.series[1]}; dotted: selection. ${rows.length} analytic samples.`;
    }
    update();
  }
  return {mount,definitions,valid};
})();
if (typeof module!=='undefined' && module.exports) module.exports=ExplainExperiments;