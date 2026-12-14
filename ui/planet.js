// Engraving-style Mars plate: illuminated terrain sampled on a sphere.
(() => {
  const ctx = document.querySelector('#planet').getContext('2d');
  if (!ctx) return;
  const cx = 350, cy = 165, radius = 143;
  for (let row = -radius; row <= radius; row += 3) {
    for (let col = -radius; col <= radius; col += 3) {
      const x = col / radius, y = row / radius;
      const z = Math.sqrt(1 - x*x - y*y);
      if (!Number.isFinite(z)) continue;
      const lon = Math.atan2(x, z), lat = Math.asin(y);
      const terrain = Math.sin(10*lon + 3*Math.sin(7*lat)) +
        .6*Math.sin(22*lat - 4*lon + Math.sin(17*lon)) + .4*Math.sin(48*lon + 21*lat);
      const light = Math.max(.05, .63*z - .59*x - .48*y);
      ctx.fillStyle = 'rgba(204,231,166,' + Math.min(1, light*(.75 + terrain*.22)) + ')';
      ctx.fillRect(cx + col, cy + row, 2.4, 1.8);
    }
  }
  ctx.strokeStyle = '#bdcf9e77';
  ctx.beginPath();
  ctx.ellipse(cx,cy,255,60,-.36,0,Math.PI*2);
  ctx.stroke();
  ctx.fillStyle = '#d3fa84';
  ctx.beginPath();
  ctx.arc(cx+238,cy-90,4,0,Math.PI*2);
  ctx.fill();
})();
