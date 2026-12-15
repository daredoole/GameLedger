// The panel embeds this same renderer so the preview and the public card agree.
// Use only the fields in the share link. Never load artwork or account data.
const WR_REPO='https://github.com/daredoole/GameLedger';
// Monochrome GameLedger mark for both the link and the painted PDF footer.
const WR_MARK='M3 2H5V22H3Q1 22 1 20V4Q1 2 3 2Z M7 2H20Q23 2 23 5V19Q23 22 20 22H7Z M12 7V17L20 12Z';
function wrappedCredit(label){
  const link=document.createElement('a');
  link.className='wr-credit';
  link.href=WR_REPO;
  link.target='_blank';
  link.rel='noopener noreferrer';
  link.setAttribute('aria-label',label+' · GitHub');
  link.title='GitHub · daredoole/GameLedger';
  const svg=document.createElementNS('http://www.w3.org/2000/svg','svg');
  svg.setAttribute('viewBox','0 0 24 24');
  svg.setAttribute('width','22');
  svg.setAttribute('height','22');
  svg.setAttribute('aria-hidden','true');
  const mark=document.createElementNS(svg.namespaceURI,'path');
  mark.setAttribute('d',WR_MARK);
  mark.setAttribute('fill-rule','evenodd');
  mark.setAttribute('fill','currentColor');
  svg.append(mark);
  link.append(svg,label+' ↗');
  return link;
}
// Canvas fillText's optional maxWidth distorts glyphs on many browsers.
// Measure in the user's actual font, then fit with type size and line breaks.
function wrappedFont(x,size,weight){
  x.font=weight+' '+size+'px system-ui,sans-serif';
  x.letterSpacing=-size*.025+'px';
}
const wrappedSegments=new Intl.Segmenter();
function wrappedChars(text){
  return Array.from(wrappedSegments.segment(text),s=>s.segment);
}
function wrappedText(x,value,left,baseline,size,width,color,weight,secondLine=0){
  const text=String(value);
  wrappedFont(x,size,weight);
  const measure=t=>x.measureText(t).width;
  let lines=[text];
  if(secondLine&&measure(text)>width*1.25){
    // Prefer a word boundary near the middle. A title can also be a single word.
    const chars=wrappedChars(text);
    const mid=Math.ceil(chars.length/2);
    let cut=mid;
    for(let n=0;n<mid/2;n++){
      if(chars[mid+n]===' '){cut=mid+n;break;}
      if(chars[mid-n]===' '){cut=mid-n;break;}
    }
    lines=[chars.slice(0,cut).join('').trim(),chars.slice(cut).join('').trim()];
    baseline-=secondLine/2;
    size=Math.floor(secondLine*.86);
    wrappedFont(x,size,weight);
  }
  const widest=Math.max(...lines.map(measure));
  if(widest>width){
    size=Math.max(Math.min(size*.6,28),Math.floor(size*width/widest));
    wrappedFont(x,size,weight);
  }
  x.fillStyle=color;
  lines.forEach((line,i)=>{
    if(measure(line)>width){
      // Very long titles still need a readable minimum. Never cut inside an emoji.
      const chars=wrappedChars(line);
      let lo=0,hi=chars.length;
      while(hi-lo>1){
        const mid=Math.floor((lo+hi)/2);
        if(measure(chars.slice(0,mid).join('')+'…')<=width)lo=mid;
        else hi=mid;
      }
      line=chars.slice(0,lo).join('')+'…';
    }
    x.fillText(line,left,baseline+i*secondLine);
  });
}
function wrappedSnapshot(canvas, {period, minutes, days, awards, game, lang}) {
  const words = {
    en: ['Play time', 'Days played', 'Achievements', 'Top game'],
    de: ['Spielzeit', 'Spieltage', 'Erfolge', 'Top-Spiel'],
    es: ['Tiempo de juego', 'Días de juego', 'Logros', 'Juego favorito'],
    fr: ['Temps de jeu', 'Jours de jeu', 'Succès', 'Jeu préféré'],
  }[lang];
  const date = period.length === 4 ? period :
    new Date(+period.slice(0,4), +period.slice(5)-1, 1).toLocaleDateString(lang, {month:'long', year:'numeric'});
  const time = minutes >= 60 ? Math.floor(minutes/60)+'h '+minutes%60+'m' : minutes+'m';
  const stats = [time, days.toLocaleString(lang), awards.toLocaleString(lang)];
  const x = canvas.getContext('2d');
  const ink='#171332', pink='#ff82cc', yellow='#ffdf54', mint='#65f6d0', paper='#fff9ef', lilac='#beb0ff';
  canvas.width=1080;
  canvas.height=1350;
  function type(text,left,baseline,size,width,color,weight=900,secondLine=0){
    wrappedText(x,text,left,baseline,size,width,color,weight,secondLine);
  }
  function box(left,top,w,h,r,color) {
    x.fillStyle=color;
    x.beginPath();
    x.roundRect(left,top,w,h,r);
    x.fill();
  }
  function shape(path,fill) {
    const p=new Path2D(path);
    x.fillStyle=fill;
    x.fill(p);
    x.stroke(p);
  }
  x.lineJoin='round';
  x.lineWidth=10;
  x.strokeStyle=ink;
  box(0,0,1080,1350,0,ink);
  box(0,0,1080,game?750:928,0,lilac);
  type('GameLedger Wrapped',50,84,48,520,ink);
  x.textAlign='right';
  type(date,1028,84,47,440,ink);
  x.textAlign='left';
  box(52,119,976,6,0,ink);
  // A tilted controller on a sunburst, in Wrapped's flat print palette.
  x.save();
  x.translate(783,game?429:505);
  x.scale(.82,.82);
  x.rotate(-.24);
  for(let i=0;i<16;i++){
    x.rotate(Math.PI/8);
    box(-10,-292,20,520,10,ink);
  }
  shape('M-245 -12 Q-218 -173 -107 -137 Q0 -111 107 -137 Q218 -173 245 -12 L278 133 Q296 255 185 218 L93 125 H-93 L-185 218 Q-296 255 -278 133 Z',ink);
  x.translate(0,-24);
  shape('M-245 -12 Q-218 -173 -107 -137 Q0 -111 107 -137 Q218 -173 245 -12 L278 133 Q296 255 185 218 L93 125 H-93 L-185 218 Q-296 255 -278 133 Z',paper);
  box(-197,-22,134,46,9,ink);box(-153,-66,46,134,9,ink);
  for(const [a,b,c] of [[97,28,pink],[170,-27,mint]]){
    box(a-39,b-34,78,80,40,ink);
    box(a-29,b-25,58,54,28,c);
  }
  box(-30,-82,60,14,7,ink);
  shape('M170 -178 Q240 -183 249 -258 Q258 -183 328 -178 Q258 -170 249 -98 Q240 -170 170 -178Z',yellow);
  shape('M-274 157 Q-208 150 -202 82 Q-195 150 -130 157 Q-195 164 -202 227 Q-208 164 -274 157Z',pink);
  x.restore();
  const y=game?0:86;
  type(words[0],51,281+y,49,406,ink,700);
  const parts=time.split(' ');
  type(parts[0],42,480+y,193,454,ink,950);
  if(parts.length>1)type(parts[1],50,602+y,108,434,ink,800);
  for(let i=0;i<2;i++){
    const left=30+i*516;
    box(left,game?779:957,504,game?283:363,34,i?mint:pink);
    type(words[i+1],left+31,game?852:1045,45,440,ink,700);
    type(stats[i+1],left+24,game?1015:1251,game?161:184,445,ink,950);
  }
  if(game){
    box(30,1082,1020,238,34,yellow);
    type(words[3],62,1152,42,930,ink,700);
    type(game,60,1256,90,955,ink,900,68);
  }
  const labels=stats.map((value,i)=>words[i]+' · '+value);
  if(game)labels.push(words[3]+' · '+game);
  canvas.setAttribute('aria-label',[date,...labels].join('. '));
}
