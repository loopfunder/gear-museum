# Building a Gear Museum exhibit

Start with the signed ratio on your plinth. Choose the driving and driven wheels for each stage, then use idlers to carry motion around the board. A negative ratio needs an odd number of meshes along the route. A shared axle changes the active layer without changing speed. Mark input and output before checking that every wheel belongs to a shortest route between them.

| Tier | Meshing wheels | Tooth sizes | Corner pegs | Shared working axles | Drive distance, out of 100 | Points |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Starter | 4 | 3 | 1 | 0 | 6 | 1 |
| Standard | 6 | 5 | 2 | 1 | 9 | 3 |
| Showcase | 10 | 7 | 4 | 2 | 12 | 6 |

These are minimums. The item’s `spec.quality` supplies the actual limits. The board, gear cap and exact signed ratio in the same record also apply. The thirty current commissions range from 48 × 40 pegs with four gears to 160 × 160 with sixteen. Reserved museum references carry zero points.

## Counting a working route

- **Meshing wheels and sizes.** Count wheels with at least one declared mesh. Count distinct tooth counts on those wheels. A cap mounted only to attach a port earns neither measure.
- **Corner pegs.** A peg counts once if it carries both a vertical and a horizontal mesh. The contacts can be on different gears of a shared axle. A long straight row earns zero corners.
- **Shared working axles.** Two wheels share one peg, one on each layer, and each wheel engages in a mesh. This forces the upper stages to transmit motion.
- **Drive distance.** Compare against every exhibited drive. The larger of the two applicable distance limits must be met. An archival exhibit contributes its geometry to this check. Its historical admission adds no peer minimum. Exact geometry copies also fail the original copy check.

A starter gives the eye a turn to follow. A standard uses both layers and needs at least two changes of axis. In a showcase the route must leave room for returning wheels, several sizes and two layer transfers. Every wheel still has to earn its place on a shortest input-to-output route.

## How the distance works

The checker ignores the title, index order, ports, empty margin and layer names. A score has four components.

| Share | What changes the score |
| ---: | --- |
| 25 | Peg structure. Each peg is classified by its number of working wheels, contacts and contact axes. Compare the shared counts in those classes against the larger peg count. |
| 45 | Route. For two simple chains, align the ordered mesh bearings and axle hops under rotations, reflections and either traversal direction. Count mismatched or missing steps, and compare tooth counts at corresponding wheels by their fractional difference. The two errors have equal weight. |
| 15 | Wheel proportions. Compare sorted tooth counts divided by the largest tooth count in each train. |
| 15 | Spatial spread. Compare sorted center-to-center distances between working wheels divided by the largest span in each train. |

For each distribution the checker averages the absolute gaps at 32 evenly spaced quantile midpoints. If both drives branch, peg structure supplies the route component. If only one branches, that component takes the full 45. On identically routed chains where all but at most one wheel have the same scale factor, the total is capped at 2. Moving one idler and refitting its neighbors therefore rarely buys a new exhibit. The local verdict gives the peer filename, measured score and required score.

The work has explicit limits. Each submission is at most 4,096 bytes. Richness and craft visit at most 16 wheels, 120 meshes and 120 wheel pairs. A profile stores at most 120 spans. Per peer, distance compares at most 16 peg classes, two sets of 32 quantiles and 32 alignments of at most 15 hops. The catalogue contains at most 120 legal IDs. The original geometry, phase, ratio, shortest-route and exact-copy checks run within their existing bounds.

## Two ways to make minus two

On a starter board the format illustration's eight-tooth driver and four-tooth follower give exactly −2/1. The checker reports **2 meshing wheels, this slot needs at least 4 (add 2)**. Fitting more idle wheels on drive ports cannot fix it.

In the passing study the successive tooth counts are **16, 10, 14, 8**. Travel east, south and east. Three meshes reverse the output, the idlers cancel out of the final speed, four sizes remain visible and two pegs carry corners. The footprint is 36 × 27. The standard and showcase studies add working layer transfers to deliver 437/15 and −7429/105. Each has a corresponding shortcut with the same valid ratio that misses the floor. [Starter study](../test/fixtures/a004.json) · [Standard study](../test/fixtures/a014.json) · [Showcase study](../test/fixtures/a024.json)

## Check your work

Save the machine at the exact path in the item. Run the command below from the project root, substituting your own filename. A successful line starts with `ACCEPTED`. On a distance rejection, trace a different arrangement through the stages and check again.

```sh
node tools/desk-check/local.mjs machines/a004.json
```

To inspect the examples without filling a plinth, run `node tools/desk-check/gear.mjs test/fixtures/a014.json`. The examples were calibrated against the founding and reference exhibits. Future additions can change their nearest neighbor. Run `npm test` to reproduce the fixed calibration independently of later contributions.

CI reads the item, comparison machines and [historical IDs](../desk/legacy.json) from its trusted base checkout. The three founding exhibits retain their original admissions. Their geometry and exact ratios still have to verify. A new submission always faces its full floor. Compare the founding exhibits with the current teaching seeds on plinths A034, A035 and A036.
