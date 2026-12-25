// Orthographic sections through layered ridges, drawn once per viewport size.
(() => {
  const canvas = document.querySelector('#mountains');
  const g = canvas.getContext('2d');
  function paint() {
    const w=canvas.clientWidth,h=canvas.clientHeight,scale=Math.min(devicePixelRatio,2);
    canvas.width=w*scale; canvas.height=h*scale;
    g.scale(scale,scale);
    let seed=34167;
    const random=()=>((seed=seed*16807%2147483647)/2147483647);
    const noise=Array.from({length:4096},random);
    function sample(n) {
      const i=Math.floor(n),f=n-i;
      return noise[i&4095]+(noise[(i+1)&4095]-noise[i&4095])*f*f*(3-2*f);
    }
    const mobile=w<680;
    const horizon=document.querySelector('#preview').offsetTop;
    const amp=mobile?100:Math.min(327,w*.208);
    const peak=(p,r)=>Math.exp(-p*p/(r*r));
    for(let i=0;i<w/7;i++){
      const x=random()*w,y=random()*h*.63;
      if(Math.abs(x-w/2)<Math.min(350,w*.39)&&y<horizon-20)continue;
      g.fillStyle='rgba(55,127,231,'+(0.1+random()*.27)+')';
      g.fillRect(x,y,1.5,1.5);
    }
    // Vertical survey marks above the snow line.
    g.font='10px monospace';
    if(!mobile) for(const [x,y] of [[.084,.246],[.213,.333],[.88,.27],[.78,.41]]){
      const a=x*w,b=y*h;
      g.strokeStyle='#688ec477';g.lineWidth=.9;g.beginPath();g.moveTo(a-4,b);g.lineTo(a+4,b);g.moveTo(a,b-4);g.lineTo(a,b+4);g.stroke();
    }
    for(let layer=0;layer<3;layer++){
      const rows=layer===2?90:40, steps=Math.ceil(w/2);
      let prev;
      for(let j=0;j<=rows;j++){
        const z=j/rows, path=new Path2D(), ys=[];
        for(let i=0;i<=steps;i++){
          const x=i/steps,t=x+(x-.5)*z*.11;
          const p=t*10+layer*7+54;
          const rough=(sample(p*4+z*.8)-.5)*.11+(sample(p*9-z*1.6)-.5)*.058+(sample(p*24+z*2)-.5)*.024;
          const ridge = [
            .36+.53*peak(t-.035,.13)+.34*peak(t-.195,.11)+.54*peak(t-.87,.16)+.28*peak(t-1,.12),
            .33+.55*peak(t-.115,.112)+.40*peak(t-.01,.09)+.26*peak(t-.235,.086)+.68*peak(t-.928,.104)+.24*peak(t-.785,.085),
            .09+.57*peak(t-.016,.115)+.27*peak(t-.14,.13)+.48*peak(t-1.012,.11)+.35*peak(t-.85,.19)
          ][layer];
          const side=Math.min(1,Math.pow(Math.abs(x-.5)*2,2)*2.1);
          const value=(ridge+rough+(sample(p*1.8+z*.9)-.5)*.14)*(.22+.78*side);
          const base=horizon+amp*(mobile?.23:.12)+layer*amp*.15;
          const y=base+amp*(z*1.08+z*z*.66)-amp*value*(1-z*.42)+amp*.08*Math.sin(z*7+t*23+layer)*z;
          ys.push(y);path.lineTo(i/steps*w,y);
        }
        const filled=new Path2D(path);
        filled.lineTo(w,h);filled.lineTo(0,h);filled.closePath();
        const tones=[[218,234,255],[180,212,255],[111,169,249]][layer];
        const shade=layer===2?Math.sin(z*5)*.14+.09:z*.14;
        g.fillStyle='rgb('+tones.map(v=>v+shade*(255-v)).join(',')+')';
        g.fill(filled);
        g.strokeStyle=['#7baff483','#5b99eb99','#276dd5ae'][layer];g.lineWidth=layer===2?.8:.65;g.stroke(path);
        if(prev) {
          g.beginPath();
          for(let k=0;k<steps;k+=mobile?4:6){
            const x=k/steps*w;g.moveTo(x,prev[k]);g.lineTo(x,ys[k]+.2);
          }
          g.strokeStyle=layer===2?'#e7f6ff8c':'#ffffff9a';g.lineWidth=.7;g.stroke();
        }
        prev=ys;
      }
    }
    // Soft atmospheric fade at the center of the valley.
    g.save();g.translate(w/2,horizon);g.scale(w*.56,amp*1.08);
    const mist=g.createRadialGradient(0,0,0,0,0,1);
    mist.addColorStop(0,'#f8fcff');mist.addColorStop(.52,'#f2faffc4');mist.addColorStop(1,'#e1efff00');
    g.fillStyle=mist;g.fillRect(-1,-1,2,2);g.restore();
  }
  let pending;
  const refresh=()=>{clearTimeout(pending);pending=setTimeout(paint,90)};
  paint();
  new ResizeObserver(refresh).observe(document.querySelector('.intro'));
  window.addEventListener('resize',refresh);
})();
