// Original inline vector product illustrations.
function art(id) {
  const color = ['#ff6029','#2651cc','#f6ca47','#eddfc4','#91cbbb','#ec6a4a','#ad9be4','#d68643'][id-1]
  const dark = '#222220'
  function rect(x,y,w,h,r,c) {
    return `<rect x="${x}" y="${y}" width="${w}" height="${h}" rx="${r}" fill="${c}"/>`
  }
  function dot(x,y,r,c) {
    return `<circle cx="${x}" cy="${y}" r="${r}" fill="${c}"/>`
  }
  const repeat = (n,fn)=>Array.from({length:n},(_,i)=>fn(i)).join('')
  const speaker = (x,y,r)=>dot(x,y,r+3,'#0005')+dot(x,y,r,dark)+
    dot(x,y,r-5,'#494944')+dot(x,y,r-7,'#151514')+dot(x,y,r*.65,'#30302e')+
    dot(x,y,r*.33,'#191918')+dot(x,y,r-5,'url(#mesh)')
  let shape
  switch ((id-1)%4) {
    case 0:
      shape = '<path d="M94 60 V35 Q94 28 101 28 H299 Q306 28 306 35 V60" stroke="#222220" stroke-width="13" fill="none"/>'+
        rect(51,66,304,164,17,'#0004')+rect(45,60,307,165,17,color)+
        rect(55,69,287,147,12,'#0001')+rect(61,76,275,29,5,dark)+
        repeat(42,i=>rect(72+i*5,81,1,i%5?6:13,0,'#ece7cc'))+
        rect(167,78,2,23,1,color)+dot(307,90,11,'#eee9d7')+dot(307,90,8,'#969387')+
        speaker(119,161,47)+speaker(278,161,47)+rect(181,122,35,21,3,dark)+
        rect(185,126,27,12,1,'#cabf95')+dot(199,169,16,dark)+dot(199,169,12,'#dedac9')+
        rect(197,156,3,9,1,dark)+repeat(3,i=>rect(183+11*i,194,8,6,1,dark))+
        rect(72,224,35,6,2,dark)+rect(288,224,35,6,2,dark)
      break
    case 1:
      shape = `<path d="M110 160 V117 A90 90 0 0 1 290 117 V160" stroke="${dark}" stroke-width="22" fill="none"/>
      <path d="M110 137 V117 A90 90 0 0 1 290 117 V137" stroke="${color}" stroke-width="15" fill="none"/>`+
        [1,-1].map(f=>`<g transform="translate(200 0) scale(${f} 1) rotate(-14 -80 170)">`+
          rect(-115,135,54,81,23,color)+rect(-83,121,41,109,18,dark)+rect(-73,126,16,97,8,'#fff1')+
          rect(-108,145,5,59,2,'#fff4')+dot(-96,177,5,'#eee9db')+'</g>').join('')
      break
    case 2:
      shape = rect(119,27,172,208,12,dark)+rect(111,20,172,208,12,color)+
        rect(122,35,150,123,7,dark)+rect(131,50,132,88,5,'#ebe2ce')+
        rect(131,59,132,12,0,'#e97247')+rect(144,77,107,38,19,dark)+
        [166,228].map(x=>dot(x,96,14,'#e6dcc6')+dot(x,96,8,dark)).join('')+
        repeat(5,i=>rect(124+i*23,175,20,29,3,i===0?'#e14524':dark))+
        repeat(5,i=>rect(246+i*5,175,2,29,1,'#0006'))
      break
    default:
      shape = rect(124,18,162,215,9,dark)+rect(113,13,163,215,9,color)+
        speaker(194,151,60)+speaker(194,54,29)+dot(139,42,6,dark)+dot(139,42,3,'#ffc42e')
  }
  return `<svg aria-hidden="true" viewBox="0 0 400 260"><ellipse cx="203" cy="237" rx="126" ry="8" fill="#17171215"/><g transform="rotate(-7 200 130)">${shape}</g></svg>`
}
