window.CowriterNetwork = function(container, items, edges, choose, attachPeek) {
  const plot = window.CowriterPlot;
  const surface = document.createElement('div');
  surface.className = 'kgArgumentGraph';
  surface.setAttribute('role','group');
  surface.setAttribute('aria-label','Source network');
  const layer = document.createElement('div');
  layer.className = 'kgWorld';
  const svg = document.createElementNS('http://www.w3.org/2000/svg','svg');
  svg.classList.add('kgEdgeLayer');
  svg.setAttribute('aria-hidden','true');
  layer.append(svg); surface.append(layer); container.append(surface);
  const nodes = items.map(item => ({item, id:item.id, neighbors:new Set()}));
  const byId = new Map(nodes.map(node => [node.id,node]));
  const links = [], relations = [];
  for (const edge of edges) {
    const source = byId.get(edge.source), target = byId.get(edge.target);
    if (!source || !target || source === target) continue;
    relations.push({source,target,edge});
    if (source.neighbors.has(target)) continue;
    source.neighbors.add(target); target.neighbors.add(source);
    const line = document.createElementNS(svg.namespaceURI,'line');
    line.classList.add('kgEdge');
    line.dataset.basis = edge.basis;
    line.dataset.relation = edge.relation;
    if (edge.incompatible) line.dataset.conflict = 'true';
    svg.append(line); links.push({source,target,line});
  }
  let active, drag, scale = 1, translateX = 0, translateY = 0, fitScale = 1;
  let spacingX = 1, spacingY = 1;
  function transform() {
    layer.classList.toggle('kgDistant',scale < .46);
    layer.style.setProperty('--label-size',`${Math.max(12,11/scale)}px`);
    layer.style.setProperty('--label-stroke',`${Math.max(3.5,3/scale)}px`);
    layer.style.transform = `translate(${translateX}px,${translateY}px) scale(${scale})`;
  }
  function center(node) {
    translateX = surface.clientWidth / 2 - node.x * spacingX * scale;
    translateY = surface.clientHeight / 2 - node.y * spacingY * scale;
    transform();
  }
  function select(node) {
    active = node;
    for (const other of nodes) {
      other.control.setAttribute('aria-pressed',other === node);
      other.control.classList.toggle('kgAdjacent',node.neighbors.has(other));
    }
    for (const link of links) link.line.classList.toggle('kgActive',link.source === node || link.target === node);
    choose(node.item,node.control,relations.filter(link => link.source === node || link.target === node).map(link => ({
      ...link.edge, other:(link.source === node ? link.target : link.source).item,
      follow:() => { const next = link.source === node ? link.target : link.source; select(next); next.control.focus(); }
    })));
  }
  for (const node of nodes) {
    const item = node.item, control = document.createElement('button');
    node.radius = Math.min(44,14 + Math.sqrt(node.neighbors.size) * 10 + (item.kind === 'file' ? 4 : 0));
    control.className = 'kgTraceNode';
    control.dataset.source = item.id;
    control.dataset.type = item.type;
    control.style.setProperty('--diameter',`${2*node.radius}px`);
    const label = document.createElement('span');
    label.textContent = item.label.length > 20 ? item.label.slice(0,19) + '…' : item.label;
    const separator = label.textContent.indexOf(':');
    if (separator > 0) {
      const suffix = label.firstChild.splitText(separator+1);
      label.insertBefore(document.createElement('wbr'),suffix);
    }
    const description = document.createElement('small'); description.textContent = item.description;
    control.append(label,description);
    control.setAttribute('aria-label',`${item.type}, ${item.label}: ${item.description}`);
    control.onclick = () => {
      select(node);
      if (matchMedia('(max-width:760px)').matches) document.getElementById('kgDetail')?.scrollIntoView({block:'nearest'});
    };
    control.addEventListener('focus',() => {
      const left = translateX + node.x * spacingX * scale, top = translateY + node.y * spacingY * scale;
      if (!surface.classList.contains('kgList') && (left < 32 || top < 32 || left > surface.clientWidth-32 || top > surface.clientHeight-32)) center(node);
    });
    attachPeek(control,item);
    node.control = control; layer.append(control);
  }
  plot.forceSimulation(nodes).stop()
    .force('link',plot.forceLink(links).distance(127).strength(.42))
    .force('charge',plot.forceManyBody().strength(-360))
    .force('horizontal',plot.forceX().strength(.043))
    .force('vertical',plot.forceY().strength(.15))
    .force('separation',plot.forceCollide(node => Math.max(node.radius+10,52)).iterations(3))
    .tick(160);
  function draw() {
    for (const node of nodes) {
      node.control.style.left = `${node.x*spacingX}px`; node.control.style.top = `${node.y*spacingY}px`;
    }
    for (const {source,target,line} of links) {
      line.setAttribute('x1',source.x*spacingX); line.setAttribute('y1',source.y*spacingY);
      line.setAttribute('x2',target.x*spacingX); line.setAttribute('y2',target.y*spacingY);
    }
  }
  function fit() {
    if (!surface.clientWidth || !surface.clientHeight) return;
    const wide = surface.clientWidth > surface.clientHeight * 1.15;
    const horizontal = Math.max(...nodes.map(node => node.x)) - Math.min(...nodes.map(node => node.x));
    const vertical = Math.max(...nodes.map(node => node.y)) - Math.min(...nodes.map(node => node.y));
    if (wide !== (horizontal > vertical)) {
      for (const node of nodes) [node.x,node.y] = [node.y,node.x];
    }
    const left = Math.min(...nodes.map(node => node.x)), right = Math.max(...nodes.map(node => node.x));
    const top = Math.min(...nodes.map(node => node.y)), bottom = Math.max(...nodes.map(node => node.y));
    const width = Math.max(1,surface.clientWidth-54), height = Math.max(1,surface.clientHeight-16);
    fitScale = Math.min(1.42,width/(right-left+124),height/(bottom-top+104));
    spacingX = Math.min(1.65,Math.max(1,(width/fitScale-124)/(right-left || 1)));
    spacingY = Math.min(1.65,Math.max(1,(height/fitScale-104)/(bottom-top || 1)));
    draw();
    scale = fitScale;
    center({x:(left+right)/2+23/(scale*spacingX),y:(top+bottom)/2});
  }
  function zoom(factor, left=surface.clientWidth/2, top=surface.clientHeight/2) {
    const next = Math.min(3,Math.max(fitScale*.6,scale*factor));
    translateX = left - (left-translateX)*next/scale;
    translateY = top - (top-translateY)*next/scale;
    scale = next; transform();
  }
  const tools = document.createElement('div'); tools.className = 'kgGraphTools';
  function tool(name, icon, action) {
    const control = document.createElement('button');
    control.title = name; control.setAttribute('aria-label',name);
    control.append(plot.createElement(icon)); control.onclick = action; tools.append(control);
    return control;
  }
  const toggle = tool('List view',plot.List,() => {
    const list = surface.classList.toggle('kgList');
    toggle.title = list ? 'Network view' : 'List view';
    toggle.setAttribute('aria-label',toggle.title);
    toggle.replaceChildren(plot.createElement(list ? plot.Network : plot.List));
    layer.scrollTop = 0;
  });
  tool('Fit network',plot.Maximize,fit);
  tool('Center selection',plot.LocateFixed,() => { scale = Math.max(1,scale); center(active); });
  tool('Zoom in',plot.ZoomIn,() => zoom(1.25));
  tool('Zoom out',plot.ZoomOut,() => zoom(.8));
  surface.append(tools);
  surface.onwheel = event => {
    if (surface.classList.contains('kgList')) return;
    event.preventDefault();
    const rect = surface.getBoundingClientRect();
    zoom(event.deltaY < 0 ? 1.12 : 1/1.12,event.clientX-rect.left,event.clientY-rect.top);
  };
  surface.onpointerdown = event => {
    if (event.button || !event.isPrimary || tools.contains(event.target) || surface.classList.contains('kgList')) return;
    const node = nodes.find(entry => entry.control.contains(event.target));
    drag = {id:event.pointerId,node,left:event.clientX,top:event.clientY,x:node?.x ?? translateX,y:node?.y ?? translateY};
  };
  surface.onpointermove = event => {
    if (drag?.id !== event.pointerId) return;
    const dx = event.clientX-drag.left, dy = event.clientY-drag.top;
    if (!drag.moving && Math.hypot(dx,dy) < 5) return;
    drag.moving = true; surface.setPointerCapture(event.pointerId);
    if (drag.node) {
      drag.node.x = drag.x + dx/(scale*spacingX); drag.node.y = drag.y + dy/(scale*spacingY); draw();
    } else {
      translateX = drag.x+dx; translateY = drag.y+dy; transform();
    }
  };
  surface.onpointerup = surface.onpointercancel = () => { drag = null; };
  surface.onpointerleave = () => { if (!drag?.moving) drag = null; };
  draw(); fit(); select(nodes[0]);
  let width = surface.clientWidth, height = surface.clientHeight;
  const observer = new ResizeObserver(() => {
    if (!surface.clientWidth || (width === surface.clientWidth && height === surface.clientHeight)) return;
    width = surface.clientWidth; height = surface.clientHeight; fit();
  });
  observer.observe(surface);
  return observer;
};