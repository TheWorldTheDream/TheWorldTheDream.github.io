// NASA Blue Marble, public domain (Reto Stöckli / NASA GSFC, Robert Simmon).
// Equirectangular 2,048×1,024 version: https://commons.wikimedia.org/wiki/File:Land_shallow_topo_2048.jpg
export async function createGlobeSurface() {
  const canvas = document.createElement('canvas');
  const gl = canvas.getContext('webgl', { alpha: true, premultipliedAlpha: false, preserveDrawingBuffer: true });
  if (!gl) return null;
  const vertex = `attribute vec2 position; void main(){gl_Position=vec4(position,0.,1.);}`;
  const fragment = `precision highp float;
    uniform sampler2D earth;
    uniform vec2 resolution;
    uniform vec2 orientation;
    uniform float radius;
    uniform float night;
    const float pi=3.14159265359;
    void main(){
      vec2 p=(gl_FragCoord.xy-resolution*.5)/radius;
      float length2=dot(p,p);
      if(length2>1.){gl_FragColor=vec4(0.);return;}
      float z=sqrt(max(0.,1.-length2));
      float forward=z*cos(orientation.y)-p.y*sin(orientation.y);
      float wy=p.y*cos(orientation.y)+z*sin(orientation.y);
      float wx=p.x*cos(orientation.x)+forward*sin(orientation.x);
      float wz=forward*cos(orientation.x)-p.x*sin(orientation.x);
      vec2 uv=vec2(atan(wx,wz)/(2.*pi)+.5,.5-asin(clamp(wy,-1.,1.))/pi);
      vec3 rgb=texture2D(earth,uv).rgb;
      float light=clamp(dot(vec3(p,z),normalize(vec3(-.45,.60,.85))),0.,1.);
      float water=smoothstep(.045,.20,rgb.b-rgb.r)*smoothstep(.018,.13,rgb.b-rgb.g);
      vec3 daylight=rgb*(.71+.43*light)+mix(vec3(.025,.045,.055),vec3(.07,.19,.27),water);
      vec3 midnight=rgb*(.28+.63*light)*vec3(.72,.91,1.18);
      rgb=mix(daylight,midnight,night);
      float atmosphere=pow(1.-z,3.);
      rgb=mix(rgb,mix(vec3(.76,.89,.94),vec3(.18,.50,.78),night),atmosphere*.7);
      gl_FragColor=vec4(rgb,1.);
    }`;
  const compile = (kind, source) => {
    const shader=gl.createShader(kind); gl.shaderSource(shader,source); gl.compileShader(shader);
    if (!gl.getShaderParameter(shader,gl.COMPILE_STATUS)) throw new Error(gl.getShaderInfoLog(shader));
    return shader;
  };
  const program=gl.createProgram();
  gl.attachShader(program,compile(gl.VERTEX_SHADER,vertex));gl.attachShader(program,compile(gl.FRAGMENT_SHADER,fragment));gl.linkProgram(program);
  if (!gl.getProgramParameter(program,gl.LINK_STATUS)) return null;
  gl.useProgram(program);
  const verts=gl.createBuffer();gl.bindBuffer(gl.ARRAY_BUFFER,verts);
  gl.bufferData(gl.ARRAY_BUFFER,new Float32Array([-1,-1,1,-1,-1,1,1,1]),gl.STATIC_DRAW);
  const position=gl.getAttribLocation(program,'position');gl.enableVertexAttribArray(position);gl.vertexAttribPointer(position,2,gl.FLOAT,false,0,0);
  const image=new Image();image.src=new URL('./media/globe-earth.jpg',import.meta.url).href;await image.decode();
  const texture=gl.createTexture();gl.bindTexture(gl.TEXTURE_2D,texture);
  gl.texImage2D(gl.TEXTURE_2D,0,gl.RGB,gl.RGB,gl.UNSIGNED_BYTE,image);
  gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MIN_FILTER,gl.LINEAR_MIPMAP_LINEAR);
  gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_MAG_FILTER,gl.LINEAR);
  gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_S,gl.REPEAT);gl.texParameteri(gl.TEXTURE_2D,gl.TEXTURE_WRAP_T,gl.CLAMP_TO_EDGE);
  gl.generateMipmap(gl.TEXTURE_2D);
  const uniforms=Object.fromEntries(['resolution','orientation','radius','night'].map(name=>[name,gl.getUniformLocation(program,name)]));
  return { draw(ctx,width,height,radius,lon,lat,dark) {
    const ratio=Math.min(devicePixelRatio || 1,1.5);
    const w=Math.round(width*ratio),h=Math.round(height*ratio);
    if(canvas.width!==w || canvas.height!==h){canvas.width=w;canvas.height=h;gl.viewport(0,0,w,h);}
    if(gl.isContextLost())return false;
    gl.uniform2f(uniforms.resolution,w,h);gl.uniform2f(uniforms.orientation,lon*Math.PI/180,lat*Math.PI/180);
    gl.uniform1f(uniforms.radius,radius*ratio);gl.uniform1f(uniforms.night,dark?1:0);
    gl.drawArrays(gl.TRIANGLE_STRIP,0,4);ctx.drawImage(canvas,0,0,width,height);return true;
  }};
}
