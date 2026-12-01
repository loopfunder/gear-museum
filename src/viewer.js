const tau = 2 * Math.PI;

export function exhibitLink(page, id) {
  const link = new URL(page);
  link.search = '';
  link.hash = id;
  return link.href;
}

export function angleAt(rate, phase, teeth, turns) {
  const [num, den] = rate.split('/').map(Number);
  return tau * ((turns * (num / den) + phase / (4 * teeth)) % 1);
}

export function selectExhibit(exhibits, hash) {
  return exhibits.find(({ id }) => `#${id}` === hash) ?? exhibits[0];
}

export function describe(machine) {
  const { input, output, gears, meshes, ratio } = machine;
  const [num, den] = ratio.split('/');
  const speed = num.replace('-', '') + (den === '1' ? '' : ` over ${den}`);
  const direction = num.startsWith('-') ? 'opposite' : 'same';
  const gearText = gears.map((g, i) =>
    `Gear ${i + 1} has ${g.teeth} teeth on layer ${g.layer + 1} at peg (${g.x}, ${g.y}).`).join(' ');
  const contacts = meshes.map(([a, b]) => `${a + 1} and ${b + 1}`).join(', ');
  return `Input gear ${input + 1} turns output gear ${output + 1} into the ${direction} direction, at ${speed} times its speed. ${gearText} Gears on the same peg share an axle. Meshing pairs: ${contacts}.`;
}

export function exhibitNote(machine) {
  const { gears, meshes, rates } = machine;
  const shared = gears.length - machine.axle_count;
  const loops = meshes.length + shared - gears.length + 1;
  const value = rate => { const [n,d] = rate.split('/').map(Number); return Math.abs(n / d); };
  const fastest = rates.reduce((best, rate, i) => value(rate) > value(rates[best]) ? i : best, 0);
  const peg = gears[fastest];
  let route;
  if (loops) route = 'The drive splits and rejoins. Follow either shortest route and the two sides arrive at the same speed.';
  else if (shared) route = `Motion passes between layers at ${shared === 1 ? 'one working axle' : shared + ' working axles'}. Isolate a layer to trace each stage.`;
  else route = 'Trace the train on one layer. The middle wheels steer the route while the first and last set the output speed.';
  return `${route} Watch wheel ${fastest + 1} at peg (${peg.x}, ${peg.y}). Its ${peg.teeth} teeth turn at ${rates[fastest].replace('-', '')} times the input speed, the fastest pace in this train.`;
}

function gearOutline(teeth) {
  const radius = teeth / 2;
  const path = new Path2D();
  const corners = [
    [-0.5, 0.87], [-0.30, 0.87], [-0.19, 1],
    [0.19, 1], [0.30, 0.87], [0.5, 0.87],
  ];
  for (let tooth = 0; tooth < teeth; tooth++) {
    for (const [offset, depth] of corners) {
      const angle = tau * (tooth + offset) / teeth;
      path.lineTo(Math.cos(angle) * radius * depth, Math.sin(angle) * radius * depth);
    }
  }
  path.closePath();
  return path;
}

function circle(ctx, radius, fill, stroke) {
  ctx.beginPath();
  ctx.arc(0, 0, radius, 0, tau);
  if (fill) {
    ctx.fillStyle = fill;
    ctx.fill();
  }
  if (stroke) {
    ctx.strokeStyle = stroke;
    ctx.stroke();
  }
}

const metal = {
  input: ['#fce093', '#b6772c', '#392923'],
  output: ['#c7e5bc', '#60997c', '#243f35'],
  low: ['#fae5b9', '#bd965c', '#47372b'],
  high: ['#ffd6ad', '#b77257', '#4a342f'],
};

function drawGear(ctx, shape, gear, angle, color, ghost) {
  const r = gear.teeth / 2;
  ctx.save();
  ctx.translate(gear.x, gear.y);
  ctx.rotate(angle);
  ctx.lineWidth = Math.min(0.35, r * 0.04);
  const [light, middle, dark] = color;
  if (ghost) ctx.globalAlpha = 0.66;
  if (r >= 4) {
    ctx.save();
    ctx.translate(0.1, 0.35);
    ctx.fillStyle = '#14231d';
    ctx.fill(shape);
    ctx.restore();
  }
  const surface = ctx.createLinearGradient(-r, -r, r, r);
  surface.addColorStop(0, light);
  surface.addColorStop(0.5, middle);
  surface.addColorStop(1, dark);
  ctx.fillStyle = surface;
  ctx.fill(shape);
  ctx.strokeStyle = light;
  ctx.stroke(shape);
  circle(ctx, r * 0.80, null, dark);
  circle(ctx, r * 0.75, null, light);
  const spokes = gear.teeth < 14 ? 4 : 6;
  for (let spoke = 0; spoke < spokes; spoke++) {
    const start = tau * spoke / spokes + 0.10;
    const end = tau * (spoke + 1) / spokes - 0.10;
    ctx.beginPath();
    ctx.arc(0, 0, r * 0.66, start, end);
    ctx.arc(0, 0, r * 0.32, end - 0.09, start + 0.09, true);
    ctx.closePath();
    ctx.fillStyle = dark;
    ctx.fill();
    ctx.lineWidth = Math.min(0.15, r * 0.025);
    ctx.strokeStyle = light;
    ctx.stroke();
  }
  ctx.beginPath();
  ctx.arc(r * 0.71, 0, r * 0.045, 0, tau);
  ctx.fillStyle = '#fff5d8';
  ctx.fill();
  circle(ctx, r * 0.27, dark, light);
  circle(ctx, Math.max(0.24, r * 0.09), '#f5e5be', null);
  ctx.restore();
}

export function createDrawing(canvas, machine, { labels = false } = {}) {
  const ctx = canvas.getContext('2d');
  if (!ctx) return () => {};
  const layers = [0, 1].map(layer => machine.gears.map((g, i) => ({ ...g, i })).filter(g => g.layer === layer));
  const outlines = machine.gears.map(g => gearOutline(g.teeth));
  const { gears, input, output, phase_quarters, rates, width, height } = machine;
  const left = Math.min(...gears.map(g => g.x - g.teeth / 2));
  const top = Math.min(...gears.map(g => g.y - g.teeth / 2));
  return (turns, layer = 'both') => {
    const { width: cssWidth, height: cssHeight } = canvas.getBoundingClientRect();
    if (!cssWidth || !cssHeight) return;
    const density = Math.min(globalThis.devicePixelRatio || 1, 2);
    const pixelWidth = Math.round(cssWidth * density);
    const pixelHeight = Math.round(cssHeight * density);
    if (canvas.width !== pixelWidth || canvas.height !== pixelHeight) {
      canvas.width = pixelWidth;
      canvas.height = pixelHeight;
    }
    ctx.setTransform(density, 0, 0, density, 0, 0);
    ctx.clearRect(0, 0, cssWidth, cssHeight);
    const room = labels ? 0.76 : 0.84;
    const scale = Math.min(cssWidth * room / width, cssHeight * room / height);
    ctx.translate((cssWidth - width * scale) / 2, (cssHeight - height * scale) / 2);
    ctx.scale(scale, scale);
    ctx.translate(-left, -top);
    for (const [level, group] of layers.entries()) {
      if (layer !== 'both' && level !== Number(layer)) continue;
      for (const g of group) {
        const color = g.i === input ? metal.input : g.i === output ? metal.output : level ? metal.high : metal.low;
        drawGear(ctx, outlines[g.i], g, angleAt(rates[g.i], phase_quarters[g.i], g.teeth, turns),
          color, layer === 'both' && !level && layers[1].length > 0);
      }
    }
    if (!labels) return;
    for (const [i, label, fill] of [[input, 'IN', '#ffe5a5'], [output, 'OUT', '#c1e6c1']]) {
      const g = gears[i];
      if (layer !== 'both' && g.layer !== Number(layer)) continue;
      ctx.save();
      ctx.translate(g.x, g.y);
      // The callout remains fixed and is offset from each turning hub.
      const unit = 1 / scale;
      const x = (g.x <= left + width / 2 ? -1 : 1) * (g.teeth / 2 + 12 * unit);
      ctx.strokeStyle = fill;
      ctx.lineWidth = unit;
      ctx.beginPath();
      ctx.moveTo(0, 0);
      ctx.lineTo(x, 0);
      ctx.stroke();
      ctx.fillStyle = '#18312b';
      ctx.fillRect(x - 15 * unit, -9 * unit, 30 * unit, 18 * unit);
      ctx.fillStyle = fill;
      ctx.font = `bold ${10 * unit}px monospace`;
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.fillText(label, x, 0);
      ctx.restore();
    }
  };
}

export function claimUrl(id) {
  return 'https://loopfunder.com/help-build/gear-museum?claim=' + encodeURIComponent(id);
}
