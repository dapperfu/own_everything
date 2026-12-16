// The review stays a normal PNG. Its uncompressed international text chunk carries the editable view.
window.CADReviewImage=(()=>{
  const encoder=new TextEncoder(),decoder=new TextDecoder('utf-8',{fatal:true});
  const header=encoder.encode('OwnEverythingReview\0\0\0\0\0');
  const signature=[137,80,78,71,13,10,26,10];
  function crc(bytes){
    let value=0xffffffff;
    for(const byte of bytes){
      value^=byte;
      for(let bit=0;bit<8;bit++)value=(value>>>1)^((value&1)?0xedb88320:0);
    }
    return (value^0xffffffff)>>>0;
  }
  function embed(url,state){
    const bytes=Uint8Array.from(atob(url.slice(url.indexOf(',')+1)),c=>c.charCodeAt(0));
    const data=encoder.encode(JSON.stringify(state)),n=header.length+data.length;
    const chunk=new Uint8Array(12+n),view=new DataView(chunk.buffer);
    view.setUint32(0,n);chunk.set(encoder.encode('iTXt'),4);chunk.set(header,8);chunk.set(data,8+header.length);
    view.setUint32(8+n,crc(chunk.subarray(4,8+n)));
    const end=bytes.length-12;
    if(String.fromCharCode(...bytes.subarray(end+4,end+8))!=='IEND')throw Error('Incomplete snapshot.');
    const output=new Uint8Array(bytes.length+chunk.length);
    output.set(bytes.subarray(0,end));output.set(chunk,end);output.set(bytes.subarray(end),end+chunk.length);
    const blocks=[];
    for(let i=0;i<output.length;i+=32768)blocks.push(String.fromCharCode(...output.subarray(i,i+32768)));
    return 'data:image/png;base64,'+btoa(blocks.join(''));
  }
  function read(buffer){
    const bytes=new Uint8Array(buffer),view=new DataView(buffer);
    if(!signature.every((v,i)=>bytes[i]===v))throw Error('Choose a review PNG saved from Design.');
    for(let i=8;i+12<=bytes.length;){
      const size=view.getUint32(i),end=i+8+size;
      if(end+4>bytes.length)throw Error('Incomplete PNG.');
      const type=String.fromCharCode(...bytes.subarray(i+4,i+8));
      if(type==='iTXt' && size>=header.length && header.every((v,j)=>bytes[i+8+j]===v)){
        if(view.getUint32(end)!==crc(bytes.subarray(i+4,end)))throw Error('The saved view is damaged.');
        return JSON.parse(decoder.decode(bytes.subarray(i+8+header.length,end)));
      }
      i=end+4;
    }
    throw Error('This PNG has no saved CAD view.');
  }
  return {embed,read};
})();
