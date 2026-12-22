/* The turning Earth on the homepage and at the start of the workspace.

   Drawn by one small program on the graphics card, without a 3D library. For each
   screen pixel it asks: which latitude and longitude is this? Then it copies the
   colour of that place from earth.webp (NASA Blue Marble).

   A "view" is what the camera sees:
     lon, lat   the place in the middle of the Earth, in degrees
     radius     the size of the Earth, in screen pixels
     x, y       how far the Earth is moved right and up from the screen centre
     flat       0 = a round Earth, 1 = the same flat projection as the web map        */

const GLOBE_VERTEX = "attribute vec2 p; void main() { gl_Position = vec4(p, 0.0, 1.0); }";
const GLOBE_FRAGMENT = `
precision highp float;
uniform vec2 screen; uniform vec4 view; uniform vec3 more; uniform sampler2D map;
const float PI = 3.14159265;                     // view = lon, lat, radius, flat   more = x, y, pixel size

float random(vec2 p) { return fract(sin(dot(p, vec2(12.9898, 78.233))) * 43758.5453); }

vec3 space(vec2 pixel) {                         // almost black, with a few small stars
  vec2 cell = floor(pixel / 26.0), inside = fract(pixel / 26.0);
  float chance = random(cell);
  vec2 place = 0.2 + 0.6 * vec2(random(cell + 7.0), random(cell + 13.0));
  float star = chance > 0.86 ? smoothstep(0.055, 0.0, length(inside - place)) * (chance - 0.8) * 4.0 : 0.0;
  return vec3(0.020, 0.027, 0.039) + star;
}

void main() {
  vec2 pixel = (gl_FragCoord.xy - screen * 0.5) / more.z;       // from the screen centre, y goes up
  vec2 fromEarth = pixel - more.xy;
  vec2 q = fromEarth / view.z;                                  // 1 = the edge of the Earth
  float r = length(q);

  // round Earth
  vec2 s = q * min(1.0, 0.999 / max(r, 0.0001));
  float z = sqrt(1.0 - dot(s, s));
  float lat = asin(clamp(s.y * cos(view.y) + z * sin(view.y), -1.0, 1.0));
  float lon = atan(s.x, z * cos(view.y) - s.y * sin(view.y));

  // flat map (Web Mercator, like the workspace map)
  float middle = log(tan(PI / 4.0 + view.y / 2.0));
  vec2 m = q / cos(view.y);
  float flatLat = 2.0 * atan(exp(middle + m.y)) - PI / 2.0;
  lat = mix(lat, flatLat, view.w); lon = mix(lon, m.x, view.w);

  vec3 land = texture2D(map, vec2((view.x + lon) / (2.0 * PI) + 0.5, 0.5 - lat / PI)).rgb;
  float sun = clamp(dot(vec3(s, z), normalize(vec3(-0.5, 0.5, 0.75))), 0.0, 1.0);
  vec3 round_ = pow(land, vec3(0.82)) * (0.12 + 1.15 * sun) + pow(1.0 - z, 3.5) * vec3(0.20, 0.42, 0.62) * (0.25 + sun);
  vec3 earth = mix(round_, pow(land, vec3(0.85)), view.w);

  float glow = exp(-max(r - 1.0, 0.0) * 16.0) * (0.15 + 0.5 * clamp(dot(normalize(q + 0.0001), vec2(-0.7, 0.7)) * 0.5 + 0.5, 0.0, 1.0));
  vec3 outside = space(gl_FragCoord.xy / more.z) + glow * vec3(0.25, 0.52, 0.80);
  float isEarth = max(smoothstep(0.0, 2.5 / view.z, 1.0 - r), view.w);
  gl_FragColor = vec4(mix(outside, earth, isEarth), 1.0);
}`;

/* Shows the Earth on a canvas and moves from one view to another.
     from, to    functions (width, height) => view
     seconds     how long the move takes
     onDone      called once, when the move is finished or cannot be shown
   Returns {stop, finish}: stop frees the graphics card, finish jumps to the end. */
window.showGlobe = function (canvas, { image, from, to, seconds, onReady = () => {}, onDone = () => {} }) {
  const gl = canvas.getContext("webgl", { antialias: false });
  const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;
  let progress = calm ? 1 : 0, started = null, stopped = false, done = false;
  const finished = () => { if (!done) { done = true; onDone(); } };
  if (!gl) { finished(); return { stop() {}, finish() {} }; }

  const shader = (type, code) => { const s = gl.createShader(type); gl.shaderSource(s, code); gl.compileShader(s); return s; };
  const program = gl.createProgram();
  gl.attachShader(program, shader(gl.VERTEX_SHADER, GLOBE_VERTEX));
  gl.attachShader(program, shader(gl.FRAGMENT_SHADER, GLOBE_FRAGMENT));
  gl.bindAttribLocation(program, 0, "p");
  gl.linkProgram(program); gl.useProgram(program);
  gl.bindBuffer(gl.ARRAY_BUFFER, gl.createBuffer());
  gl.bufferData(gl.ARRAY_BUFFER, new Float32Array([-1, -1, 3, -1, -1, 3]), gl.STATIC_DRAW);  // one big triangle
  gl.enableVertexAttribArray(0); gl.vertexAttribPointer(0, 2, gl.FLOAT, false, 0, 0);
  const uniform = name => gl.getUniformLocation(program, name);

  function draw() {
    const width = canvas.clientWidth, height = canvas.clientHeight, scale = Math.min(devicePixelRatio || 1, 2);
    if (stopped || !width) return;
    if (canvas.width !== Math.round(width * scale) || canvas.height !== Math.round(height * scale)) {
      canvas.width = Math.round(width * scale); canvas.height = Math.round(height * scale);
      gl.viewport(0, 0, canvas.width, canvas.height);
    }
    const a = from(width, height), b = to(width, height), rad = Math.PI / 180;
    const t = progress * progress * progress * (progress * (6 * progress - 15) + 10);   // slow, fast, slow
    const mix = key => a[key] + (b[key] - a[key]) * t;
    const radius = a.radius * Math.pow(b.radius / a.radius, t);                         // an even zoom
    const flat = b.flat * Math.min(1, Math.max(0, (t - 0.55) / 0.45));                  // flatten near the end
    gl.uniform2f(uniform("screen"), canvas.width, canvas.height);
    gl.uniform4f(uniform("view"), mix("lon") * rad, mix("lat") * rad, radius, flat);
    gl.uniform3f(uniform("more"), mix("x"), mix("y"), scale);
    gl.drawArrays(gl.TRIANGLES, 0, 3);
  }
  function animate(now) {
    if (stopped) return;
    started = started ?? now;
    progress = Math.max(progress, Math.min((now - started) / 1000 / seconds, 1));
    draw();
    progress < 1 ? requestAnimationFrame(animate) : finished();                         // no work after the end
  }

  const resize = new ResizeObserver(draw);
  const picture = new Image();
  picture.onerror = finished;
  picture.onload = () => {
    if (stopped) return;
    gl.bindTexture(gl.TEXTURE_2D, gl.createTexture());
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGB, gl.RGB, gl.UNSIGNED_BYTE, picture);
    gl.generateMipmap(gl.TEXTURE_2D);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR_MIPMAP_LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    draw(); resize.observe(canvas); onReady();
    if (calm) finished(); else setTimeout(() => requestAnimationFrame(animate), 500);
  };
  picture.src = image;
  return {
    stop() { stopped = true; resize.disconnect(); gl.getExtension("WEBGL_lose_context")?.loseContext(); },
    finish() { progress = 1; draw(); finished(); },
  };
};
