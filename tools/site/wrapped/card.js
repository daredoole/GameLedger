// The panel embeds this same renderer so the preview and the public card agree.
// Use only the fields in the share link. Never load artwork or account data.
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
  function type(text, left, baseline, size, width, color, weight=900) {
    x.fillStyle=color;
    x.font=weight+' '+size+'px system-ui,sans-serif';
    x.letterSpacing=-size*.045+'px';
    x.fillText(text,left,baseline,width);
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
    const chars=Array.from(game);
    if(chars.length>24){
      const cut=Math.ceil(chars.length/2);
      type(chars.slice(0,cut).join(''),60,1220,59,955,ink);
      type(chars.slice(cut).join(''),60,1288,59,955,ink);
    }else type(game,60,1270,90,955,ink);
  }
  const labels=stats.map((value,i)=>words[i]+' · '+value);
  if(game)labels.push(words[3]+' · '+game);
  canvas.setAttribute('aria-label',[date,...labels].join('. '));
}
