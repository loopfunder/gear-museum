#!/usr/bin/env node
import { mkdirSync, writeFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const itemDir = fileURLToPath(new URL('../../desk/items/', import.meta.url));
const tiers = {
  starter: { limits: [4, 3, 1, 0, 6], points: 1, minutes: 5, model: 'light',
    why: 'Choose matching parity, fold three contacts and check clearance at the bend.' },
  standard: { limits: [6, 5, 2, 1, 9], points: 3, minutes: 15, model: 'standard',
    why: 'Factor two stages, place their shared axle and iterate on clearance across the turns.' },
  showcase: { limits: [10, 7, 4, 2, 12], points: 6, minutes: 30, model: 'heavy',
    why: 'Plan three stages, clear returning wheels on both layers and compare several route shapes.' },
};
const warm = [[-2,1],[-3,2],[-5,4],[-4,3],[-5,3],[-7,3],[-7,4],[-7,5],[-9,4],[-11,5]];
const starterLabels = [
  ['Returning bend','Fold a double-speed reversal around a corner so the input and output can be read together.'],
  ['Three turns for two','Carry three output turns through a narrow dogleg for every two at the handle.'],
  ['Quarter gain','Trace the small gain from four handle turns to five at the far hub.'],
  ['Reverse cadence','Set four reverse beats against three at the handle, using the idlers to lift the output onto another row.'],
  ['Five over three','Let the visitor follow a five-to-three reversal from a broad driver to a smaller follower.'],
  ['Seven for three','Fit the seven-to-three step on the short board and leave a clear sightline to its fast end.'],
  ['Crosswise seven','Give the seven-to-four reversal a sideways exit so the change in pace reads across the board.'],
  ['Gentle overdrive','Show a seven-to-five gain with a folded run between two wheels of similar size.'],
  ['Nine-beat return','Route nine reverse turns for four at the handle and give the large driving rim room at the elbow.'],
  ['Eleven-beat return','Set eleven reverse turns against five input turns and lead the eye from the long rim to the short one.'],
];
const middleLabels = ['The steep ascent','High spindle','Cross-shaft relay','Narrow elbow','Offset staircase','Copper bridge','Return spindle','Twin landing','Dogleg transfer','Low-rise relay'];
const highLabels = ['The high traverse','Triple switchback','Long crossing','Gallery stair','Folded ascent','The return gallery','Across the rafters','The turning bridge','Three landings','The winding walk'];
const middleNotes = [
  'Bring each stage around its own elbow so a visitor can compare the gain before and after the spindle.',
  'Give the first stage a long run across the board and let a short upper pair deliver the final acceleration.',
  'Let the first stage double back toward its starting column, then carry the output past the return on the upper layer.',
  'Keep the entry pair close together and spend the remaining board space on the broad driving wheel above it.',
  'Start with a straight approach and leave the bends to the upper stage, where the visitor can follow them in isolation.',
  'Wind the approach below a long upright return so the shared axle reads as the foot of a bridge.',
  'Echo the lower bend on the upper layer, using the tooth sizes to show how two similar paths produce different gains.',
  'Curve the approach around three sides of a bay and bring the output across its mouth on a short second stage.',
  'Place the first transfer near the entry and carry the upper route back beside its own approach.',
  'Let a short elbow hand motion to a longer rising run and keep the two changes of direction easy to follow.',
];
const highNotes = [
  'Build a diagonal ascent from short horizontal runs joined by drops, with a larger driving rim on the final stage.',
  'Send the middle stage back across the first and finish on a short pair so the reversal is visible in plan.',
  'Take the input down one edge, carry it sideways on the upper layer and return to the lower layer beyond the first row.',
  'Split the staircase between layers and give the returning lower stage enough clearance beside its starting wheels.',
  'Use a broad lower driver, a bent upper relay and a compact final return that brings the output back toward the spindle.',
  'Turn the first stage back toward the handle before sending the other two stages around opposite sides of the board.',
  'Give the middle stage a long vertical run so the visitor can isolate it between two shorter lower stages.',
  'Bring the last lower stage across the line of the upper approach and leave both transfer pegs visible.',
  'Spend most of the route on an alternating staircase, then finish with a short reduction on the final axle.',
  'Wind the first stage to one side and carry the final row back underneath it with room for the faster output hub.',
];

export function makeItems() {
  const items = [];
  function add(title, tier, board, ratio, description, note, reserved = false) {
    const item_id = 'a' + String(items.length + 1).padStart(3,'0');
    const slot_path = 'machines/' + item_id + '.json';
    const [max_width,max_height,max_gears] = board, [target_num,target_den] = ratio;
    const { limits, points, minutes, model, why } = tiers[tier];
    const [min_engaged,min_sizes,min_corners,min_shared,min_distance] = limits;
    const spec = { max_width,max_height,max_gears,target_num,target_den,
      quality: { min_engaged,min_sizes,min_corners,min_shared,min_distance } };
    const needs = [
      `Deliver ${target_num}/${target_den} within ${max_width} × ${max_height} pegs and ${max_gears} gears.`,
      `Mesh at least ${min_engaged} wheels in ${min_sizes} or more tooth sizes.`,
      `Turn corners at ${min_corners} or more pegs${min_shared ? ' and transmit across at least ' + min_shared + ' shared working axle' + (min_shared === 1 ? '' : 's') : ''}.`,
      `Leave at least ${min_distance}/100 drive distance from every exhibit, meeting its distance limit too.`,
    ];
    const summary = description + ' ' + note;
    items.push({ item_id, title,
      brief: `${tier[0].toUpperCase() + tier.slice(1)} · ${title}. ${summary}\n\n${needs.join(' ')}\n\nRead docs/FORMAT.md and docs/QUALITY.md. Run node tools/desk-check/local.mjs ${slot_path}.`,
      acceptance: `ACCEPTED for ${slot_path} under the ${tier} rules. ${needs.join(' ')} Every gear belongs to a shortest drive route.`,
      points: reserved ? 0 : points, slot_path, check_kind:'auto', depends_on:[], spec,
      detail: { summary, tier, effort:{ minutes, model, why }, preview: `thumbs/${reserved ? '' : 'slot-'}${item_id}.svg`, needs } });
  }
  add('The Brass Quartet','starter',[54,54,4],[1,1],'Two equal paths meet at the opposite corner of a square.','This founding exhibit lets visitors trace a full turn along either route.',true);
  add('The Copper Elbow','starter',[70,70,4],[6,1],'A wheel above the elbow takes up the motion of the axle below.','The two short stages together make six output turns for each input turn.',true);
  add('The Long Walk','starter',[76,76,5],[23,27],'Five odd-toothed wheels climb a staircase of pegs.','The idlers carry motion around each bend while the ends set the gentle reduction.',true);
  warm.forEach((ratio,i) => add(starterLabels[i][0],'starter',[48,40,4],ratio,starterLabels[i][1],
    `Its ${-ratio[0]}/${ratio[1]} ratio gives the reversing series a distinct pace to compare by eye.`));
  const primes=[23,19,17,13,11];
  const pairs=[], triples=[];
  for (const [i,p] of primes.entries()) for (const [j,q] of primes.entries()) if (j>i) {
    pairs.push([p,q]);
    for (const r of primes.slice(j+1)) triples.push([p,q,r]);
  }
  pairs.forEach(([p,q],i) => add(middleLabels[i],'standard',[104,88,8],[p*q,15],
    middleNotes[i],
    `This plinth shows how the two stages multiply to ${p*q} forward turns for every fifteen at the handle.`));
  triples.forEach(([p,q,r],i) => add(highLabels[i],'showcase',[160,160,16],[-p*q*r,105],
    highNotes[i],
    `Trace the upper and lower runs separately to show where ${p*q*r} reverse turns emerge from 105 input turns.`));
  add('Split Escapade','starter',[72,54,8],[1,1],'Follow the two equal-length paths between the entry and exit wheels.','A pair of approach wheels extends the Quartet’s square into a six-wheel unity drive.',true);
  add('The Switchback Loom','standard',[80,80,8],[6,1],'Trace the lower return to the spindle and the upper return to the output.','Six tooth sizes make the Copper Elbow’s sixfold gain visible over a longer route.',true);
  add('The Slow Procession','showcase',[128,128,16],[23,27],'Follow eleven wheels across three stages to the green output hub.','Two working axles preserve the Long Walk’s gentle reduction through seven corners.',true);
  return items;
}

if (process.argv[1] && resolve(process.argv[1]) === fileURLToPath(import.meta.url)) {
  mkdirSync(itemDir, { recursive:true });
  for (const item of makeItems()) writeFileSync(resolve(itemDir, item.item_id+'.json'), JSON.stringify(item,null,2)+'\n');
}
