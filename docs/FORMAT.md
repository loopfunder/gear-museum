# Machine format

Claim one plinth and add its one file, such as `machines/a004.json`. Each plinth's
item record in `desk/items/` fixes its board, gear budget and output ratio.
Use Node 22 to check your file:

```sh
node tools/desk-check/local.mjs machines/a004.json
```

An `ACCEPTED` line names the plinth and reports the gears, axles, meshes, occupied
footprint and exact signed output ratio. The PR gate separately checks that the
slot is new, its file is the only change, and the PR title is the item ID
after trimming surrounding whitespace.
The local command uses the item records and other machine files in your working
folder. CI uses the versions on the checked base commit.

## Complete example

This pair turns the output twice as fast as the input, in the opposite direction.

```json
{
  "id": "a004",
  "title": "Bench pair",
  "input": 0,
  "output": 1,
  "gears": [
    { "x": 8, "y": 8, "teeth": 8, "layer": 0 },
    { "x": 14, "y": 8, "teeth": 4, "layer": 0 }
  ],
  "meshes": [[0, 1]]
}
```

## Fields and bounds

| Field | Rule |
| --- | --- |
| `id` | Must match the filename stem. Slot IDs range from `a001` to `a120`. The item must exist in `desk/items/`. |
| `title` | 1 to 60 ASCII characters. Start with a letter or digit. Use letters, digits, spaces, apostrophes, commas or hyphens. Omit leading and trailing spaces. |
| `gears` | Array of 2 to 16 gears, subject to the item's `max_gears`. Every gear has exactly `x`, `y`, `teeth`, and `layer`. |
| `x`, `y` | Whole-number peg coordinates in `0..160`, increasing right and down. All gear edges must fit inside the item's board. |
| `teeth` | Whole number in `4..48`. A gear with `t` teeth has ideal pitch radius `t / 2` peg units. |
| `layer` | Either `0` or `1` (shown as layer 1 or 2 in the museum). |
| `input`, `output` | Indices into `gears`, starting from 0. Use distinct gears on distinct pegs. |
| `meshes` | Array of 1 to 120 pairs of distinct, in-range gear indices. Each unordered pair can appear once. |

Include all six top-level fields and no others. Use UTF-8 JSON, at most 4,096
bytes. Numbers use plain base-10 integer notation, without a decimal point,
exponent or negative zero. The parser rejects a byte order mark, NUL bytes,
duplicate keys (including escaped spellings), the keys `__proto__`,
`constructor` and `prototype`, malformed JSON, and more than three nested
objects or arrays. The file contains no executable content or external assets.

The base-branch item `spec` contains exactly `max_width`, `max_height`,
`max_gears`, `target_num`, and `target_den`. Width and height are in `4..160`;
gear limits are in `2..16`. The target is a nonzero reduced fraction with a
positive denominator. Its numerator's magnitude and denominator are at most
2,147,483,647. Item records use UTF-8 JSON with unique keys and plain integer
number tokens. The checker refuses missing or malformed base item data.

## Geometry and motion

1. **Fit the board.** It runs from `x=0` to `max_width` and `y=0` to
   `max_height`, inclusive. Fit the whole pitch circle of every gear, including
   rims in both layers. A pitch circle may just touch the board edge.
2. **Use fixed axles.** One gear at most can occupy a given peg in a given layer.
   A gear in each layer at the same peg shares one rigid axle. The two gears
   always have the same signed angular velocity. A gear's initial angle on
   that axle is free. Different-layer gears may overlap in plan view.
3. **Mesh only at exact horizontal or vertical contact.** For each declared
   pair, the layers must match and the center distance must equal the sum of
   pitch radii. For gears with tooth counts `a` and `b`, the required separation
   is `(a+b)/2`. If the sum is odd, there is no such whole-peg contact.
4. **Declare every contact and avoid all overlap.** Every same-layer pair
   is checked, including pairs absent from `meshes`. Undeclared pitch circles
   must be strictly separated. The check compares `4*(dx*dx+dy*dy)` with
   `(a+b)*(a+b)` so a near miss cannot round into a mesh.
5. **Drive every gear and avoid a lock.** Start with input speed `1`. A mesh
   with driving gear `a` and driven gear `b` multiplies speed by `-a/b`.
   A shared axle multiplies it by `1`. Every gear must be reachable and all
   routes to it must agree exactly. The check also solves initial tooth/gap
   alignment through each layer in quarter tooth pitches. This models phases
   at ideal contacts; the displayed tooth outline is schematic.
6. **Use every gear on a shortest drive route.** Count each mesh and each
   shared-axle hop as one step. Every gear must belong to at least one
   shortest route from input to output. Equal-length parallel routes are
   allowed. Dead ends and longer bypasses are rejected.
7. **Hit the exact ratio.** Positive means the same direction as the input.
   Negative means the opposite direction. The reduced signed fraction must
   match `target_num / target_den` exactly. Use products of fractions when
   planning a compound drive, and keep track of the number of meshes.
8. **Make a distinct train.** The check rejects an identical arrangement
   under any translation, quarter turn, mirror, or a combination of these,
   including exchanging the two layers. Every legal machine has a horizontal
   or vertical mesh, so these are all rotations or reflections that take a
   legal arrangement onto another legal arrangement. Title, ID, ordering,
   unused board margin and the choice of drive ports do not affect this test.
   Only wheels that engage in a mesh distinguish designs. Adding or changing a
   wheel that merely attaches a port to an existing axle leaves the same drive.
   The tooth counts and relative positions of the engaged wheels are part of the design. The check
   compares against machine files on base and stops if a base entry is unreadable
   or fails its own item spec. Deliberate rescaling, adding a meshing idler or changing engaged
   tooth counts can make a distinct train.

## Design tips

For a warm-up, pick tooth counts in the ratio the item requests. Put both
gears in layer 0 and use a horizontal span equal to their summed radii. For a
compound drive, put the second stage on a different layer and start it on
the previous stage's final peg. A one-layer idler reverses direction again
without changing the magnitude. Make a rough drawing and leave room at a
bend for every gear in that layer. Run the local check after every stage.

The format models fixed-axis spur-gear kinematics using ideal pitch circles.
A physical design also needs suitable tooth profiles, addendum and dedendum,
hardware clearance, structural support and load calculations.
