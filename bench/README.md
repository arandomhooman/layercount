# The test

50 places in five scrolls. Every method gets one point and the same surface prediction, and has to bring back the papyrus sheet that this point
lies on. What it brings back is compared with a published surface of that sheet. Two smaller tests ask whether [letters show on it](#letters) and whether the
[sheet numbers count right](#counting-windings).

In short:

- **One click:** layercount gets 63 % of the window on the right sheet and puts 17 % on another one, GrowPatch with the seed held (the best of its four variants) 62 % and 22 % (mean of 50 places in
  five scrolls). In that there is no clear difference between the two. At 31 places at least 90 % of what layercount draws is right, against 22 (21 when GrowPatch was run again).
- **46 more clicks** in three of the scrolls: 57 against 56 % right, no clear difference; 29 against 36 % on another sheet, a difference that holds with every spot counted once, though not without PHerc. 1447 ([more](#46-more-clicks-in-three-scrolls)).
- **Counting:** 96.6 % of neighbouring sheets come out one apart in PHercParis4 and 78.6 % in PHerc. 0332, where many are pressed together. Of the pairs that the tool writes
  into its files, 94 % are right in PHerc. 0139, the scroll it was tuned on.
- **Letters:** of 57 letters and signs that others found, an ink model finds 40 on the published surfaces, 30 on layercount's flat sheets and 31 on GrowPatch's with the seed held.
- **Somebody else's spots:** at 12 spots in PHerc. 0139 that we had no part in choosing it did much worse, 44 % right against 50 % for GrowPatch with the seed held ([table](#twelve-spots-that-somebody-else-picked)).
- **What this doesn't show:** how it does in a sixth scroll or on pieces of more than 16 cm², and whether its pairs can make a spiral fit better: our one trial was [inconclusive](#do-the-pairs-make-a-spiral-fit-better).

## The places

The known surfaces, all public:

| Scroll | Known surface | Places |
|---|---|---|
| PHerc. 0211 | segment `20261028201525-crop1711-lines123-v9` of the open data | 12 |
| PHerc. 0358 | surface X5 of The Greek Library Team's First Letters entry, [l-pommeret/PHerc0358-first-letters](https://github.com/l-pommeret/PHerc0358-first-letters) | 8 |
| PHerc. 0306B | segment `20261028110559-w074own_touchup_V5Rc` of the open data | 9 |
| PHerc. 1447 | segments w058, w060 and w062 of the open data (`2026092818314...`) | 9 |
| PHerc. 0139 | segments w023 to w059 of the open data | 12 |

They were made by people with other tools, so they aren't perfect either, but nobody has built them with layercount. One of them is related to it,
though: the surface of PHerc. 0358 was made with the "pile" follower that the walk through the slab here goes back to (8 places).

Some of their faults are known. [villa issue 3076](https://github.com/ScrollPrize/villa/issues/3076) shows where w058 of PHerc. 1447 runs through a gap between sheets, and that lies in our window 1447_03; a sixth of 1447_02 is touched as well. Without the
three places on w058 the result is much the same: 65 % of the window right against 62 for GrowPatch with the seed held, 30 clean pieces against 22. The issue also names points in PHerc. 0139 where w045 to w047 change sheets; none of them lies in a window. It has more such blocks
without coordinates, and we haven't checked those.

**At three places the known surface itself may be at fault.** At 0306B_02, _03 and _07 every method gets only 1 to 5 % right, and there the known surface is stretched or torn more than at any other place: 10.8, 3.6 and 5.8 % of its quads in the window
have a side over 1.5 times the usual length, which in a method's surface would count as a tear (2.3 % at 0306B_01, where every method has about 65 % right or more, under 1 % everywhere else). In a slice of 0306B_03 it climbs over several layers right beside the click.
We noticed this after the test, so the places stay in the table. Without the two above 5 %, a limit written down before the counting, layercount has 66.0 % right and 16.9 % on another sheet, GrowPatch with the seed held 64.3 and 20.6: the lead in what is right stays at 1.7 points, the one in what is wrong shrinks from 4.8 to 3.7
([reference.py](reference.py)).

The places were picked by a rule before any method had run, and nobody looked at one before it was on the list:

- A square lattice of points, 20 mm apart, goes over the flat grid of every known surface, with one point on its middle. A place is the window of
  20 x 20 mm around a point. It counts if the known surface fills at least half of it.
- A scroll with fewer than 8 places gets a closer lattice, 2 mm less at a time. One with more than 12 keeps 12, evenly spread over the list.
- The seed is the node of the known surface nearest to the lattice point that has a predicted face within 3 voxels, moved onto that face:
  about what a person would click on.

[places.json](places.json) has all of them, with the seed as z, y, x.

## The methods

| | |
|---|---|
| **layercount** | Its default settings: a window of 22 x 22 mm, a slab of 48 voxels to either side, 2 mm further with every pass, at most 9 passes; after 45 minutes a place counts as empty. The settings were tried out at four other places (two in PHerc. 0211, two in 0139, points of the lattice that the rule had left over), then written down, then all 50 places were run once. Besides the prediction it reads the scan itself. Only the clicked sheet counts (`--layers 0 0`). |
| **GrowPatch** | `vc_grow_seg_from_seed` of VC3D, build ecd2c46 of 23 December 2026, on the same prediction `surface-m7` and its published normal grids: mode `seed`, steps of 20 voxels, 75 generations (14 mm in every direction), random seed 1, at most 60 minutes, everything else at its default. We did not tune it. VC3D's dialog has two more growth modes, *Projection* and *Streamline*, which follow the scan's own layering and not the prediction, and hold the seed: those were not tested. |
| **GrowPatch, seed held** | The same with `seed_anchor_xyz`, which keeps one node of the surface at the clicked point (by Chase Hendrick, [villa #2063](https://github.com/ScrollPrize/villa/pull/2063); off by default). |
| **GrowPatch, merger lock** | The same as the first with `merger_lock_enable`, a guard against jumping where the prediction has grown two sheets together (by Po-Han Shih, [villa #2900](https://github.com/ScrollPrize/villa/pull/2900); off by default). |
| **GrowPatch, both** | With the held seed and the merger lock. |
| **HerculeX sheet** | For comparison with whole-scroll work: the published sheets of [broekzak/herculex_sheets](https://huggingface.co/datasets/broekzak/herculex_sheets), which exist for three of the five scrolls. *Nearest winding* is the one that passes nearest to the seed, *best winding* the one nearby that covers most of the window rightly, picked with the known surface in hand, so the most that the sheet can give. |

Every place had 2 threads and no GPU. layercount ran on a machine with 4 processors, two places at a time, GrowPatch partly on one like that and partly on one
with 8, four at a time, so the minutes can only be compared roughly.

What a careful reader should know:

- **The numbers were measured with the version that was frozen before the test**, not with the tidied code in this repository. The tidied code
  was then run at all 50 places too, installed with `pip` on another machine: at 48 places its surface is exactly the same, at the other two (0211_03 and
  0211_07) the outer edge differs a little, and the shares are the same: 63.5 % right, 16.9 % on another sheet, 19.7 % empty. What has changed in it since
  are messages, a warning, the two neighbouring sheets with their picture, the reading of finer scans and the form of the files. The clicked sheet of the example is the same with and without them.
- **GrowPatch was run twice, because the first run was unfair to it.** We had given it a limit of 12.5 mm of the scroll's height to either side of the
  seed. When one corner of a patch reaches such a limit, plain GrowPatch stops growing on every side ([villa issue
  2104](https://github.com/ScrollPrize/villa/issues/2104)), and 47 of its 50 patches had ended like that. We found out after the test. So it was run again at all 50 places, by a rule written down
  before: no limits, 60 minutes instead of 25, and besides the two variants of the first run (plain, merger lock) the two that hold the seed. All four
  are in the table, and the text compares layercount with the best of them. In the first run the plain one had got 50 % right, 28 % on another sheet and
  22 % empty, the one with the lock 48, 34 and 18. layercount wasn't run again for this.
- **GrowPatch a second time.** With two threads it doesn't repeat itself exactly, so we ran it again (`--rng-seed 2`), with about the same result: with the seed held 62 % right and 21 % on another sheet at all 50 places (62 and 22 there in the first run); with both settings 63 % right and 16 % on another sheet at the 18 places that we had time for (62 and 15 there in the first run). With the seed held it had 21 clean pieces instead of 22, started on the right sheet at 45 places instead of 47, and slipped 2.0 times a place instead of 2.4. (As it is it wasn't run again, with the merger lock it came to 3 places.)
- **Not everything was blind.** Before the settings were fixed, GrowPatch's results at some of the 50 places had been seen, and so had the predicted
  faces around the seeds; one part of the method, the small disc around the seed that says in every pass which sheet is meant, came from
  looking at those. No surface of layercount had been computed at any of the 50 places.
- **A second variant was tried and is not in this repository:** started from the nearest HerculeX winding instead of a point, at the 29 places
  that have one. It got 22 % right: it ran out of time at 13 of them, and where it finished it was behind the one-point version (40 against 49 %).
- **Others have found much the same for plain GrowPatch.** [Starting points](https://github.com/allanon2/vesuvius-mac-2um/tree/main/starting-points) has 47 % of its traces on the known sheet of PHerc. 0846A and 33 % on
  another; [vesuvius-sheet-reseat](https://github.com/hayasheesh/vesuvius-sheet-reseat) 25 to 37 % on a wrong sheet in five scrolls. Neither saw a clear gain from the merger lock at new points either. It was made
  for junctions, and its author reports gains where an existing patch is continued, which nobody has tested here.
- **The places aren't independent.** 8 to 12 of them share a scroll, so the ranges below, from drawing places at random, say little about how it
  would go in a sixth scroll. With whole scrolls drawn instead, the difference to GrowPatch with the seed held is +1.7 points (−2.4 to +4.9) in the right share and −4.8 points (−8.3 to −0.1) on another sheet. With five scrolls even that is rough.
  And the nine places in PHerc. 1447 are only three spots, each on three nearby sheets, at most 2 mm apart. We noticed that after the release. With each spot counted once (44 instead of 50) the differences to GrowPatch with the seed held are +2.7 points (95 % range, spots drawn at random: −1.8 to +7.9) and −6.1 (−11.5 to −1.5), so this comparison stays much the same.

## What is counted

A surface is cut into cells of about 4 voxels, and every cell looks up how high above the known surface it lies. The heights fall into
separate heaps: around 0, and a whole sheet or more away. Within 6 voxels a cell is on the right sheet, otherwise on another one.

- **Only clear parts are judged.** The known surface has to lie within 3 voxels of one predicted face, with no second one within 9. Elsewhere it runs
  between two faces, and nobody can say which of them is meant. Every method follows the same prediction, so this favours none. With every part judged, layercount has 58 % right and 21 % on another sheet, GrowPatch with the seed held 57 and 25, and the order of the methods stays the same.
- **Usual offset.** Methods draw a sheet at slightly different depths (the front, the middle). The usual one of every method in a scroll, a
  voxel or two, is taken off first.
- **Once around.** Where a surface has gone once around the scroll and passes the window again as the next sheet, that isn't a mistake.
- **Front or back doesn't count.** A page that shows the back of the right sheet is on the right sheet. With the version in this repository that is so at 5 of the 50 places, all in PHerc. 0306B and
  1447, whose axis isn't published; at the 32 places in the other scrolls it shows the same side as the published surface. (The frozen version had two more, in PHerc. 0211.) GrowPatch doesn't say which side is the front.
- **Tears.** A quad of a mesh with a side longer than 1.5 steps is a hole, for every method alike.
- *Right share of its own area*: of what the method draws in the window. *Largest right piece*: what hangs together on the right sheet without a
  tear.
- *Slips*: separate patches on another sheet, at least 1 mm² of each judged. Until all results were in, a patch with an unclear stretch in the middle counted as two or more. That
  had made layercount's lead look larger (2.3 against 4.1), so it was changed. Five ways of counting were compared for that; four show a lead for layercount, the fifth, with the unclear
  parts judged like the others, shows none (3.9 a place, against 3.7 for plain GrowPatch and 4.3 with the seed held): there every method gets patches that may be the known surface's own mistake. And when GrowPatch was run again, half of the
  lead was gone (2.0 a place with the seed held instead of 2.4, against layercount's 1.6), so we don't claim one. A surface that lies on another sheet all over counts as one slip: that is why plain GrowPatch has fewer than the one with the
  seed held, though more of it is wrong.
- *Clean pieces*: at how many places at least 90 % of what the method draws in the window is on the right sheet. This one was added after the results of layercount and of
  plain GrowPatch had been seen, and before those of the three other variants. The lead doesn't hang on the 90 %: at 80 % it is 35 against 29 for GrowPatch with the seed held, at 95 % 26 against 18. With the
  unclear parts judged too it is 25 against 15 at 80 %; at 90 %, which few pieces reach then, 13 against 12.

[score.py](score.py) has every detail, and [the tests](../tests/test_score.py) check it on made-up surfaces whose answer is known.

## Results

[scores.json](scores.json) has them all; `python tables.py scores.json` prints what follows, `python charts.py scores.json ../docs` draws the pictures.

### All places

| Method | Right sheet | Other sheet | Empty | Right share of its own area | Clean pieces | Largest right piece | Slips |
|---|---|---|---|---|---|---|---|
| GrowPatch | 54% | 30% | 16% | 60% | 17 of 50 | 1.17 of 2.00 cm² | 2.0 |
| GrowPatch, seed held | 62% | 22% | 17% | 70% | 22 of 50 | 1.37 of 2.00 cm² | 2.4 |
| GrowPatch, merger lock | 49% | 33% | 19% | 55% | 12 of 50 | 1.06 of 2.00 cm² | 2.1 |
| GrowPatch, both | 59% | 23% | 18% | 67% | 16 of 50 | 1.30 of 2.00 cm² | 2.2 |
| layercount | 63% | 17% | 20% | 75% | 31 of 50 | 1.41 of 2.00 cm² | 1.6 |

The best GrowPatch variant is **GrowPatch, seed held**.

- Clean pieces, at least 90 and 95 % of what is drawn on the right sheet: GrowPatch 17 and 13; GrowPatch, seed held 22 and 18; GrowPatch, merger lock 12 and 7; GrowPatch, both 16 and 9; layercount 31 and 26.
- Medians instead of means, right and other sheet in %: GrowPatch 64 / 20; GrowPatch, seed held 70 / 11; GrowPatch, merger lock 59 / 24; GrowPatch, both 67 / 16; layercount 75 / 3.
- Against GrowPatch: better at 25, the same (within 2 points) at 16, worse at 9 of 50 places; mean difference +9.9 points (95 % range +3.4 to +17.4).
- Against GrowPatch, seed held: better at 14, the same (within 2 points) at 25, worse at 11 of 50 places; mean difference +1.7 points (95 % range -2.6 to +6.6).
- Against GrowPatch, merger lock: better at 29, the same (within 2 points) at 17, worse at 4 of 50 places; mean difference +14.9 points (95 % range +7.1 to +23.1).
- Against GrowPatch, both: better at 23, the same (within 2 points) at 22, worse at 5 of 50 places; mean difference +4.7 points (95 % range -0.8 to +10.0).
- Places where the finished surface has left its own seed: GrowPatch at 11; GrowPatch, seed held at 0; GrowPatch, merger lock at 12; GrowPatch, both at 0; layercount at 2.
- Only the 48 places where neither layercount nor GrowPatch, seed held has: 65% against 63% on the right sheet.
- Against GrowPatch, seed held: better at 13, the same (within 2 points) at 25, worse at 10 of 48 places; mean difference +2.1 points (95 % range -1.9 to +6.8).
- Only the 37 places where neither layercount nor GrowPatch has: 66% against 63% on the right sheet.
- Against GrowPatch: better at 16, the same (within 2 points) at 15, worse at 6 of 37 places; mean difference +3.2 points (95 % range -0.3 to +7.0).
- In every scroll the place where layercount is furthest ahead of it and the one where it is furthest behind: 0211_11 (+30 points) and 0211_01 (-0 points); 0358_01 (+70 points) and 0358_08 (-25 points); 0306B_08 (+10 points) and 0306B_09 (-14 points); 1447_01 (+6 points) and 1447_02 (-43 points); 0139_02 (+51 points) and 0139_04 (-21 points).

### Scroll by scroll

| Scroll | Places | Judged | GrowPatch | GrowPatch, seed held | GrowPatch, merger lock | GrowPatch, both | layercount |
|---|---|---|---|---|---|---|---|
| 0211 | 12 | 78% | 64 / 6 / 31 | 66 / 4 / 29 | 58 / 12 / 30 | 68 / 2 / 30 | 70 / 1 / 30 |
| 0358 | 8 | 49% | 45 / 40 / 15 | 48 / 38 / 14 | 42 / 42 / 16 | 48 / 37 / 15 | 52 / 30 / 18 |
| 0306B | 9 | 68% | 53 / 29 / 18 | 57 / 24 / 20 | 45 / 32 / 22 | 50 / 29 / 21 | 55 / 15 / 30 |
| 1447 | 9 | 45% | 34 / 49 / 17 | 48 / 32 / 20 | 30 / 46 / 24 | 41 / 37 / 22 | 43 / 37 / 20 |
| 0139 | 12 | 74% | 64 / 35 / 1 | 80 / 18 / 1 | 60 / 37 / 2 | 76 / 21 / 3 | 87 / 10 / 3 |

Right / other / empty in % of the judged part of the window.

### 46 more clicks in three scrolls

Later we shifted the lattice by half a step on the published sheets of PHerc. 0306B, 1447 and 0139 and clicked again, at least 8 mm on the flattened grid from every earlier place on the same sheet (0211 and 0358 have no room left). That gave 48 places; two were left out
before any tool ran there, because over 5 % of the known surface in their windows is stretched or torn ([as above](#the-places)). Settings and usual offsets are those of the test. Some windows overlap earlier ones, so these are new clicks on known sheets, not new
parts of the scrolls. layercount ran there first, to try out a change that then failed (below); GrowPatch with the seed held was added after layercount's numbers had been seen, with the way of comparing written down before its own.

| | places | layercount | GrowPatch, seed held |
|---|---|---|---|
| **all** | 46 | **57 / 29 / 14** | **56 / 36 / 8** |
| 0306B | 6 | 55 / 31 / 13 | 54 / 39 / 7 |
| 1447 | 20 | 45 / 31 / 24 | 43 / 43 / 14 |
| 0139 | 20 | 70 / 26 / 4 | 68 / 29 / 3 |

Right / other sheet / empty in % of the judged part of the window.

- **Right sheet:** no clear difference, as in the test. **Another sheet:** layercount puts less there. In PHerc. 1447 the known sheets lie so close to one another that several clicks fall
  on the same spot, so clicks less than 5 mm apart (linked in chains) count as one group. Over the 29 groups layercount minus GrowPatch is +1.8 points right (95 % range, groups drawn at random: −2.8 to +6.4) and −6.2 on another sheet (−11.7 to −1.2).
  The second difference hangs on PHerc. 1447: without that scroll it is −4.8 (−10.0 to +0.4) and no longer sure.
- **A part of that is caution:** layercount leaves 14 % of the judged area empty, GrowPatch 8 %. Of what each draws, 64 % is right on average for layercount (45 pieces, one click gave none) and 58 % for GrowPatch (46).
- Place by place layercount has over 2 points more of the right sheet at 18 of the 46, GrowPatch at 11. Clean pieces (at least 90 % of what is drawn is right): 17 against 12. Starting on the right sheet: 44 against 46.
- **Both scored lower in PHerc. 0139 than in the test:** layercount has 70 % right at the twenty and 87 at the twelve of the test, GrowPatch 68 and 80. Of layercount's lead there (7 points in the test, on the scroll that it was tuned on) 2 are left. At 5 of the twenty layercount starts on the right sheet but covers under 20 % of it, because it leaves it further out (10 % right on average there, 90 at the
  other 15); GrowPatch has 22 and 83 at the same clicks. In the test that happened to layercount at one of twelve.
- **What failed:** a change to the numbering, extra links that follow the scan alone over 32 and 64 voxels. At the 50 places it had gained 0.7 points of the right sheet, over these groups it lost 0.5. It isn't in this repository.

[more.json](more.json) has the clicks, the groups and the shares, and `python more.py` works out the differences and ranges from it.

### The 29 places that a HerculeX sheet passes

| Method | Right sheet | Other sheet | Empty | Right share of its own area | Clean pieces | Largest right piece | Slips |
|---|---|---|---|---|---|---|---|
| HerculeX sheet, nearest winding | 56% | 22% | 21% | 64% | 12 of 29 | 0.72 of 1.71 cm² | 1.7 |
| HerculeX sheet, best winding | 65% | 17% | 18% | 73% | 13 of 29 | 0.87 of 1.71 cm² | 1.7 |
| GrowPatch | 49% | 29% | 22% | 60% | 10 of 29 | 0.87 of 1.71 cm² | 2.1 |
| GrowPatch, seed held | 56% | 22% | 22% | 68% | 12 of 29 | 0.99 of 1.71 cm² | 2.6 |
| GrowPatch, merger lock | 45% | 31% | 24% | 55% | 8 of 29 | 0.77 of 1.71 cm² | 1.8 |
| GrowPatch, both | 54% | 22% | 23% | 68% | 12 of 29 | 0.98 of 1.71 cm² | 1.9 |
| layercount | 56% | 20% | 24% | 74% | 17 of 29 | 1.01 of 1.71 cm² | 1.5 |

### Every place

| Place | Judged | GrowPatch | GrowPatch, seed held | GrowPatch, merger lock | GrowPatch, both | layercount | HerculeX sheet, best winding |
|---|---|---|---|---|---|---|---|
| 0211_01 | 1.6 cm² | 63 / 1 / 36 | 64 / 0 / 36 | 64 / 0 / 36 | 64 / 0 / 36 | 64 / 0 / 36 | 91 / 1 / 9 |
| 0211_02 | 1.4 cm² | 74 / 2 / 24 | 74 / 2 / 24 | 74 / 2 / 24 | 74 / 2 / 24 | 75 / 1 / 24 | 85 / 1 / 14 |
| 0211_03 | 1.6 cm² | 23 / 16 / 61 | 27 / 12 / 61 | 31 / 7 / 62 | 27 / 12 / 61 | 38 / 1 / 61 | 99 / 0 / 0 |
| 0211_04 | 1.9 cm² | 100 / 0 / 0 | 100 / 0 / 0 | 100 / 0 / 0 | 100 / 0 / 0 | 100 / 0 / 0 | 100 / 0 / 0 |
| 0211_05 | 2.1 cm² | 66 / 0 / 34 | 66 / 0 / 34 | 66 / 0 / 34 | 66 / 0 / 34 | 66 / 0 / 34 | 92 / 1 / 8 |
| 0211_06 | 1.7 cm² | 74 / 2 / 24 | 74 / 2 / 24 | 74 / 2 / 24 | 74 / 2 / 24 | 75 / 1 / 24 | 88 / 1 / 12 |
| 0211_07 | 2.0 cm² | 28 / 12 / 61 | 38 / 2 / 61 | 9 / 30 / 61 | 38 / 1 / 61 | 38 / 1 / 61 | 96 / 0 / 3 |
| 0211_08 | 2.5 cm² | 96 / 4 / 0 | 100 / 0 / 0 | 72 / 28 / 0 | 100 / 0 / 0 | 100 / 0 / 0 | 94 / 5 / 0 |
| 0211_09 | 1.9 cm² | 62 / 4 / 34 | 65 / 1 / 34 | 26 / 40 / 34 | 66 / 0 / 34 | 65 / 0 / 35 | 92 / 0 / 7 |
| 0211_10 | 1.5 cm² | 77 / 1 / 22 | 77 / 1 / 22 | 75 / 2 / 22 | 77 / 1 / 22 | 77 / 1 / 22 | 91 / 0 / 9 |
| 0211_11 | 1.6 cm² | 0 / 25 / 74 | 10 / 33 / 57 | 0 / 36 / 64 | 37 / 4 / 59 | 40 / 1 / 59 | 100 / 0 / 0 |
| 0211_12 | 2.0 cm² | 100 / 0 / 0 | 100 / 0 / 0 | 100 / 0 / 0 | 100 / 0 / 0 | 100 / 0 / 0 | 93 / 7 / 0 |
| 0358_01 | 1.1 cm² | 33 / 47 / 20 | 8 / 69 / 23 | 23 / 67 / 9 | 11 / 76 / 13 | 78 / 13 / 9 | 32 / 48 / 20 |
| 0358_02 | 1.3 cm² | 14 / 51 / 36 | 19 / 40 / 41 | 19 / 37 / 45 | 17 / 44 / 39 | 8 / 51 / 41 | 11 / 30 / 59 |
| 0358_03 | 1.8 cm² | 66 / 25 / 8 | 68 / 24 / 7 | 65 / 18 / 17 | 62 / 18 / 20 | 74 / 9 / 16 | 27 / 33 / 40 |
| 0358_04 | 1.8 cm² | 76 / 22 / 3 | 82 / 16 / 2 | 57 / 40 / 3 | 72 / 25 / 3 | 84 / 8 / 8 | 38 / 38 / 24 |
| 0358_05 | 1.1 cm² | 65 / 31 / 4 | 77 / 19 / 4 | 77 / 18 / 5 | 76 / 17 / 7 | 76 / 8 / 16 | 64 / 18 / 19 |
| 0358_06 | 1.1 cm² | 29 / 49 / 22 | 45 / 40 / 14 | 24 / 68 / 8 | 56 / 29 / 15 | 24 / 56 / 20 | 19 / 36 / 45 |
| 0358_07 | 1.5 cm² | 51 / 34 / 15 | 55 / 33 / 12 | 50 / 27 / 23 | 53 / 31 / 16 | 63 / 17 / 20 | 10 / 46 / 44 |
| 0358_08 | 1.6 cm² | 25 / 63 / 12 | 31 / 64 / 5 | 22 / 58 / 19 | 40 / 54 / 6 | 5 / 78 / 16 | 43 / 30 / 27 |
| 0306B_01 | 1.8 cm² | 98 / 2 / 0 | 96 / 4 / 1 | 87 / 12 / 1 | 65 / 32 / 3 | 93 / 1 / 6 |  |
| 0306B_02 | 1.4 cm² | 2 / 63 / 35 | 1 / 71 / 28 | 1 / 62 / 36 | 2 / 46 / 52 | 2 / 10 / 88 |  |
| 0306B_03 | 1.0 cm² | 3 / 49 / 48 | 3 / 48 / 49 | 3 / 46 / 51 | 3 / 50 / 47 | 3 / 46 / 51 |  |
| 0306B_04 | 2.7 cm² | 34 / 62 / 4 | 77 / 16 / 7 | 4 / 70 / 26 | 63 / 31 / 6 | 64 / 12 / 24 |  |
| 0306B_05 | 3.5 cm² | 95 / 3 / 2 | 94 / 4 / 2 | 88 / 8 / 3 | 87 / 10 / 3 | 89 / 4 / 7 |  |
| 0306B_06 | 3.4 cm² | 82 / 16 / 2 | 82 / 17 / 1 | 79 / 19 / 2 | 80 / 19 / 2 | 87 / 8 / 5 |  |
| 0306B_07 | 0.8 cm² | 4 / 28 / 68 | 2 / 23 / 75 | 3 / 22 / 75 | 2 / 24 / 74 | 5 / 22 / 73 |  |
| 0306B_08 | 1.8 cm² | 66 / 33 / 2 | 59 / 29 / 12 | 62 / 33 / 5 | 70 / 28 / 2 | 69 / 30 / 1 |  |
| 0306B_09 | 2.1 cm² | 96 / 4 / 0 | 97 / 3 / 0 | 79 / 21 / 0 | 75 / 24 / 1 | 83 / 2 / 15 |  |
| 1447_01 | 2.1 cm² | 77 / 7 / 16 | 74 / 11 / 15 | 39 / 17 / 44 | 38 / 35 / 27 | 80 / 1 / 19 | 76 / 12 / 12 |
| 1447_02 | 1.4 cm² | 30 / 54 / 16 | 44 / 40 / 16 | 70 / 15 / 15 | 73 / 12 / 16 | 1 / 82 / 16 | 80 / 9 / 11 |
| 1447_03 | 0.9 cm² | 55 / 38 / 7 | 57 / 21 / 22 | 18 / 76 / 5 | 22 / 49 / 29 | 50 / 19 / 31 | 54 / 27 / 19 |
| 1447_04 | 2.2 cm² | 4 / 88 / 8 | 4 / 82 / 14 | 3 / 81 / 16 | 4 / 61 / 35 | 4 / 82 / 14 | 53 / 3 / 44 |
| 1447_05 | 2.4 cm² | 65 / 2 / 33 | 65 / 2 / 33 | 65 / 1 / 33 | 65 / 2 / 33 | 66 / 1 / 33 | 78 / 2 / 20 |
| 1447_06 | 1.8 cm² | 2 / 89 / 8 | 8 / 61 / 31 | 0 / 72 / 28 | 3 / 88 / 9 | 2 / 85 / 13 | 6 / 81 / 12 |
| 1447_07 | 2.5 cm² | 0 / 90 / 10 | 89 / 2 / 9 | 1 / 88 / 12 | 87 / 5 / 9 | 90 / 1 / 9 | 74 / 4 / 22 |
| 1447_08 | 2.1 cm² | 70 / 9 / 21 | 72 / 6 / 22 | 68 / 9 / 23 | 71 / 7 / 22 | 73 / 5 / 22 | 65 / 15 / 20 |
| 1447_09 | 0.9 cm² | 3 / 62 / 35 | 20 / 64 / 15 | 5 / 59 / 36 | 9 / 72 / 19 | 20 / 58 / 22 | 26 / 54 / 20 |
| 0139_01 | 2.9 cm² | 89 / 10 / 0 | 90 / 10 / 0 | 89 / 10 / 1 | 91 / 8 / 1 | 95 / 0 / 5 |  |
| 0139_02 | 2.3 cm² | 56 / 42 / 2 | 44 / 54 / 2 | 49 / 49 / 2 | 68 / 30 / 2 | 95 / 3 / 2 |  |
| 0139_03 | 3.3 cm² | 99 / 1 / 0 | 98 / 1 / 0 | 84 / 14 / 1 | 82 / 17 / 1 | 97 / 1 / 2 |  |
| 0139_04 | 2.7 cm² | 82 / 18 / 1 | 83 / 17 / 1 | 85 / 15 / 1 | 83 / 16 / 1 | 62 / 35 / 2 |  |
| 0139_05 | 2.6 cm² | 95 / 5 / 0 | 95 / 5 / 0 | 99 / 1 / 0 | 98 / 2 / 0 | 99 / 1 / 0 |  |
| 0139_06 | 1.9 cm² | 12 / 84 / 5 | 16 / 78 / 6 | 13 / 80 / 7 | 8 / 85 / 7 | 19 / 73 / 8 |  |
| 0139_07 | 2.9 cm² | 99 / 1 / 0 | 99 / 1 / 0 | 98 / 2 / 0 | 99 / 1 / 0 | 100 / 0 / 0 |  |
| 0139_08 | 3.4 cm² | 3 / 97 / 0 | 98 / 2 / 0 | 1 / 99 / 0 | 75 / 8 / 18 | 99 / 1 / 0 |  |
| 0139_09 | 2.2 cm² | 87 / 12 / 0 | 96 / 4 / 0 | 70 / 28 / 1 | 84 / 16 / 0 | 96 / 3 / 1 |  |
| 0139_10 | 2.6 cm² | 46 / 49 / 5 | 49 / 47 / 4 | 44 / 50 / 6 | 44 / 51 / 5 | 84 / 6 / 9 |  |
| 0139_11 | 3.4 cm² | 99 / 1 / 0 | 99 / 1 / 0 | 92 / 8 / 1 | 87 / 11 / 2 | 99 / 0 / 1 |  |
| 0139_12 | 2.2 cm² | 3 / 97 / 0 | 98 / 2 / 0 | 1 / 92 / 6 | 92 / 7 / 1 | 98 / 2 / 0 |  |

### Usual offset from the known surface, in voxels

| Method | 0211 | 0358 | 0306B | 1447 | 0139 |
|---|---|---|---|---|---|
| GrowPatch | +0.7 | -2.1 | -0.0 | +0.5 | -0.1 |
| GrowPatch, seed held | +0.7 | -2.1 | -0.0 | +0.1 | -0.3 |
| GrowPatch, merger lock | +0.8 | -1.8 | -0.1 | +0.1 | -0.1 |
| GrowPatch, both | +0.7 | -2.2 | -0.0 | -0.0 | -0.3 |
| layercount | +1.8 | -1.0 | +0.9 | +1.1 | +0.5 |
| HerculeX sheet, nearest winding | +0.7 | -2.1 |  | +0.5 |  |
| HerculeX sheet, best winding | +0.7 | -2.5 |  | +0.6 |  |

### The sheets on either side

Every run numbers all sheets around the click, so the next ones can be taken out of it as well. Here the clicked sheet (0), the one before it (-1) and the one behind it (+1) were each scored whole, like any
surface above and with the same usual offset. *Best of the three* is at every place the one that covers most of the right sheet. Choosing it needs the known surface, so this is **an upper bound** for somebody
who looks at the three and picks. It was looked at after the test, with the version of the test, by taking the sheets out of its saved last pass again (the clicked one scores within 0.13 points of the published result
at every place). The two averages and the two counts over all 50 places were planned before the numbers were seen; the rows by scroll and everything below came after.

| | places | clicked sheet: right | on another | best of the three: right | on another | a neighbour has over 2 points more | over 20 |
|---|---|---|---|---|---|---|---|
| **all** | 50 | 63.5 % | 16.8 % | **72.2 %** | **8.2 %** | 9 | 8 |
| 0211 | 12 | 69.8 % | 0.5 % | 69.8 % | 0.5 % | 0 | 0 |
| 0358 | 8 | 51.5 % | 30.2 % | 69.8 % | 12.9 % | 3 | 3 |
| 0306B | 9 | 55.0 % | 15.0 % | 55.8 % | 14.6 % | 1 | 0 |
| 1447 | 9 | 42.8 % | 37.1 % | 70.5 % | 8.8 % | 4 | 4 |
| 0139 | 12 | 87.0 % | 10.5 % | 89.9 % | 7.7 % | 1 | 1 |

At 11 places more of the clicked sheet lies on another one than on the right one. Eight of these are the ones with over 20 points to gain:

| | better one | clicked: right | better one: right | on another | clicked one passes the start check | better one, too |
|---|---|---|---|---|---|---|
| 0139_06 | +1 | 19 % | 54 % | 39 % | yes | no |
| 0358_02 | +1 | 8 % | 52 % | 11 % | no | yes |
| 0358_06 | -1 | 24 % | 52 % | 30 % | yes | no |
| 0358_08 | +1 | 5 % | 79 % | 6 % | yes | yes |
| 1447_02 | -1 | 1 % | 83 % | 1 % | no | no |
| 1447_04 | +1 | 4 % | 78 % | 4 % | yes | no |
| 1447_06 | +1 | 2 % | 72 % | 15 % | no | no |
| 1447_09 | +1 | 20 % | 43 % | 33 % | no | no |

(1447_06 and _09 are one spot on two nearby sheets, so these are eight places at seven spots.)

The start check asks whether most of what is drawn within 0.5 mm of the click is on the right sheet. At six of the eight the better neighbour fails it, so a look at the click alone can't settle which to take. The numbers say the same: near the click (40 voxels)
the known surface has number 0 in the median at 48 of the 50 places, these eight included; over the whole slab its most common number at these eight is the neighbour's. Two simple ways of letting the tool choose, where its sheet passes 2.4 voxels or more from the click (13 places), were tried on
these same places: always the sheet behind, or the one that lies nearer. Both made the average worse (60.6 and 59.5 % right). So the tool always gives 0 as its answer, and the neighbours beside it. Two sheets to either side instead of one add almost nothing (72.3 %).

At the twelve spots below, with their stricter measure, the best of the three has 48.1 % of the fibre right and 30.6 % on another sheet, the clicked one 43.6 and 33.3; a neighbour is clearly better at 2 of the 12.
[neighbours.json](neighbours.json) has the shares of all 50 places. [three.py](three.py) draws the picture on the front page.

## Twelve spots that somebody else picked

After the release AndreasHad, from the Vesuvius Challenge's Discord, ran layercount at 12 spots in PHerc. 0139 and put the results there. The spots were drawn by lot from places where the challenge's team had traced a fibre by hand,
and each click lies on its fibre. We had no part in the choice. Thanks to AndreasHad for the test, for the script and for the leave to show it here.

**Their measure** asks about the numbering: at every point of the fibre, between which two numbered layers does it lie, and is that the same place as at the click? Our own run of the same 12 clicks, scored with their script, comes
within 4 points of their numbers at 9 of the 10 spots with a result. (At spot 5, where little can be judged, it gives 52 % instead of 9; and spot 6 gave us a surface, with a warning.)

**Ours** works for GrowPatch as well, which has no numbers. It is a distance check like that of the 50 places, but along a line: at every point of the fibre it looks for cells of the surface along the papyrus' normal, up to 28 voxels
to either side and less than 5 beside it. A cell within 4.5 voxels, after the method's usual offset (the median height, separately for fibres up the scroll and round it), counts as right, only cells further away as another sheet, none at all
as empty. The rule was written down after AndreasHad's table had been seen, but before either tool's surfaces were scored with it. GrowPatch ran as in the big test, with its seed moved onto the nearest predicted voxel.

| Spot | Click (x, y, z) | Fibre runs | Their check | layercount: right / other / empty, % | GrowPatch, seed held | GrowPatch |
|---|---|---|---|---|---|---|
| 0 | 2923, 2790, 17282 | round the scroll | slips, 59 % (of 76 %), warned | 18 / 60 / 23 | 48 / 48 / 5 | 39 / 56 / 5 |
| 1 | 1104, 3849, 4377 | round the scroll | slips, 65 % (of 73 %) | 51 / 40 / 10 | 73 / 26 / 1 | 75 / 24 / 0 |
| 2 | 5602, 2528, 11274 | up the scroll | stays, 99 % (of 88 %) | 61 / 39 / 0 | 64 / 36 / 0 | 60 / 40 / 0 |
| 3 | 1659, 3245, 6571 | up the scroll | slips, 60 % (of 97 %) | 48 / 52 / 0 | 55 / 45 / 0 | 1 / 98 / 1 |
| 4 | 2766, 3363, 3214 | round the scroll | slips, 76 % (of 42 %) | 30 / 12 / 58 | 55 / 45 / 0 | 53 / 47 / 0 |
| 5 | 3064, 4151, 13133 | up the scroll | slips, 9 % (of 41 %), warned | 19 / 28 / 52 | 9 / 34 / 58 | 1 / 6 / 94 |
| 6 | 1695, 2339, 15553 | round the scroll | no result | 14 / 60 / 26 | 36 / 61 / 3 | 26 / 73 / 1 |
| 7 | 2257, 2038, 4930 | round the scroll | stays, 100 % (of 91 %) | 93 / 7 / 0 | 91 / 9 / 0 | 89 / 11 / 0 |
| 8 | 4088, 2923, 8070 | up the scroll | no result | 0 / 0 / 100 | 4 / 24 / 72 | 7 / 15 / 78 |
| 9 | 1410, 3087, 3860 | up the scroll | slips, 75 % (of 83 %) | 58 / 34 / 8 | 45 / 55 / 0 | 37 / 63 / 0 |
| 10 | 2695, 4161, 3815 | round the scroll | stays, 100 % (of 96 %) | 95 / 5 / 0 | 94 / 6 / 0 | 95 / 5 / 0 |
| 11 | 2647, 4667, 10716 | up the scroll | slips, 63 % (of 96 %) | 36 / 64 / 0 | 26 / 58 / 16 | 27 / 45 / 28 |
| **Mean** | | | 71 % at 10 spots | **44 / 33 / 23** | **50 / 37 / 13** | **43 / 40 / 17** |

- **Against GrowPatch with the seed held** layercount is better at 3 spots, the same (within 2 points) at 2 and worse at 7: −6.3 points right on average, 95 % range −14.5 to +1.6. Against plain GrowPatch it is better at 5, the same at 2 and
  worse at 5 (+1.0). At least 90 % of what is drawn is right at 2, 2 and 1 spots.
- GrowPatch doesn't give exactly the same surface every time: run again it gets 51 % with the seed held and 40 % without.
- **The limit was changed once,** from the 6 voxels of the big test to 4.5, before anything had been scored: AndreasHad pointed out that the next sheet is often only about 10 voxels away in this scroll. With 4, 5 or 6 voxels the order of the
  three stays the same (41, 46 and 51 % right for layercount, 47, 53 and 58 % for GrowPatch with the seed held).
- **Where the lead comes from.** Both tools give a sheet along 73 % of the fibre, and there GrowPatch with the seed held is right on 62 %, layercount on 57 %. That makes about 60 % of the lead; the other 40 % comes from points where only one of
  them gives a sheet.
- **Agreement is no proof here.** The two lie close together along 54 % of the fibre, and both are right on 63 % of that (89 % of the window at the 50 places). (Looked at after the test.)
- **The empty parts** are hardly ever holes in the piece: spot 8 has no sheet at all, and elsewhere the piece ends too early or passes by on a sheet more than 28 voxels away.
- **At spots 5 and 8 there are no clear layers in the prediction:** the predicted surfaces around the click have no common direction. That can be measured before anything grows: 0.86 and 0.72 there on a scale from 0 to 1, at most 0.05 at the other ten spots and at
  most 0.20 at our 50 places. From version 0.1.1 on layercount warns above 0.3. That limit comes from these twelve spots, so whether the warning is worth something elsewhere isn't known yet.
- **Growing longer doesn't cure it.** With a window of 30 mm and 14 passes (`--size 30 30 --passes 14`, almost three times the time) layercount gets 41 % right, 38 % on another sheet and 21 % empty here. At our 50 places the same setting gives 67 % right
  instead of 63 and 18 % on another sheet instead of 17. We had said beforehand that it only becomes the preset if it helps at both, so it stays an option.
- **What it says about our own test:** the 50 places lie on published sheets, these mostly don't (only spot 10 lies on a published surface, and spot 8 next to one). In the big test both tools have far more right in this scroll, 87 % (layercount)
  and 80 % (GrowPatch with the seed held).

The fibres belong to the team that traced them and aren't in this repository.

## Larger pieces

Three windows of 40 x 40 mm, four times the area. The rule, written down before: from every scroll whose known surface fills at least three quarters of such a window
somewhere, the place where it fills most. That gives 0139_11, 0306B_05 and 1447_08; the known surfaces of PHerc. 0211 and 0358 are too narrow. The seeds are
the same as before, the settings grow with the window: 18 passes for layercount, 150 generations for GrowPatch, for both four times the time.

| Place | judged | layercount | GrowPatch | GrowPatch, seed held |
|---|---|---|---|---|
| 0139_11 | 12.7 cm² | 98 / 2 / 0 | 87 / 13 / 0 | 82 / 18 / 1 |
| 0306B_05 | 10.3 cm² | 84 / 9 / 7 | 87 / 7 / 6 | 82 / 10 / 7 |
| 1447_08 | 5.5 cm² | 64 / 5 / 31 | 49 / 25 / 26 | 64 / 6 / 30 |
| **mean** | | **82 / 5 / 13** | **75 / 15 / 11** | **76 / 11 / 12** |
| the same three in windows of 20 x 20 mm | | 87 / 3 / 10 | 88 / 4 / 8 | 88 / 4 / 8 |

Right / other / empty in % of the judged part of the window.

Largest unbroken right piece: 0139_11 layercount 12.5, GrowPatch 11.0, GrowPatch, seed held 10.4 cm²; 0306B_05 layercount 8.7, GrowPatch 9.0, GrowPatch, seed held 8.5 cm²; 1447_08 layercount 3.5, GrowPatch 2.7, GrowPatch, seed held 3.5 cm².
Minutes on two threads: layercount 62, 112, 91; GrowPatch 114, 227, 184; GrowPatch, seed held 151, 165, 187. Three places are too few to say which tool is better on large pieces.

## Letters

Do letters show on a surface from one click? The letters are the published ones whose position we know and that lie in one of the 50 windows: 57 at 16 places. 27 have a published reading, 10 are signs that the winners marked, and 20 are
spots on published ink labels, whose card doesn't say who drew them or how. [Reader V5](https://github.com/DomRusso2/reader-v5) (by Domenico Russo) reads every surface in the same way, with its own settings; by its card it has never seen PHerc. 0211, 0306B and 1447 in training (0358 isn't mentioned).
Which side of the sheet is the written one was decided on the published surface alone. A letter counts as found if at least 0.7 mm² of the strongest 6 % of the ink on a surface lie in its box or within 1.2 mm of its stroke.

There are two tests, both by rules written down before anything of them was read, but after the results above were known:

- **On the tools' own flat sheets.** That is what a user gets, with two differences: a sheet that had come out from the back was mirrored first (3 of layercount's 22 and 14 of GrowPatch's 22), and GrowPatch's grid, a node every 20 voxels, was
  filled in to one every 4. Two of layercount's three, in PHerc. 0211, come out from the front with the version in this repository, which knows that scroll's axis. A spot of the sheet belongs to a letter if its nearest point on the published surface does, and only ink where the tool is on the right sheet counts.
- **On the layout of the published surface.** The tools' surfaces only give the depth there, so this one tests where the sheet lies, not how it is flattened. It was run first; the other one was added because this one leaves that open.

| Scroll | Letters | in the windows | published surface | own flat sheet: layercount | own flat sheet: GrowPatch, seed held | published layout: layercount | published layout: GrowPatch, seed held |
|---|---|---|---|---|---|---|---|
| PHerc. 0211 | line 2 of the prize reading (Priyank Aranke's image, read by the Vesuvius Challenge papyrology team) | 12 | 5 | 5 | 3 | 4 | 3 |
| PHerc. 0306B | the prize reading (Liam Warner and Nicola Bodill) | 15 | 12 | 12 | 12 | 12 | 12 |
| PHerc. 0358 | signs marked in The Greek Library Team's entry, no reading | 10 | 10 | 9 | 8 | 9 | 9 |
| PHerc. 1447 | spots on the ink labels of w058 and w060 (published by Youssef Nader, no reading) | 20 | 13 | 4 | 8 | 8 | 9 |
| **all** | | **57** | **40** | **30** | **31** | **33** | **33** |
| with a published reading | | 27 | 17 | 17 | 15 | 16 | 15 |
| by chance | the same letters, moved along the page by 3 to 8 mm (mean of 200 draws; they often land on other letters) | | 9 | 5 | 7 | 6 | 7 |

- **It doesn't say which tool is better.** Of the 40 letters on the published surface 27 are found again on layercount's own sheets and 29 on GrowPatch's. In PHerc. 1447 GrowPatch is ahead (8 against 4 of 20), in 0211 and 0358 layercount by 2 and 1.
- **Letters are lost mostly with the sheet.** At 38 of the 57 letters at least half of the spot on layercount's own sheet is on the right one. 29 of those are found, and 28 of the same 38 on the published surface. For GrowPatch it is 39 letters, 31 found, 31 on the published
  surface. Without PHerc. 0211, whose positions are the least certain, layercount has 24 of 30 and the published surface 26. (Counted after the test.)
- **Upright or not.** No sheet was turned before it was read. layercount's have the scroll's axis upright, never more than 17 degrees off at the 50 places of the test and at most 5 at 40 of them, so that lines of text run roughly level. GrowPatch's come out turned by any angle, by more than 45 degrees at 36.
- The test on the published layout also counts ink that shows although the tool runs more than 6 voxels off the right sheet: 4 letters for layercount, 3 for GrowPatch.
- **Three of the letters in PHerc. 1447 were left out at first**, because the surface used in an earlier check has holes there. A review found that, when the first test's results were known. Without them it is 38, 33 and 33 of 54 on the layout of the published surface.
- The published reading of PHerc. 0211 has no exact positions. A letter's position is the strongest ink that the public maps of three older models show at its place on the published surface ([Argus V3](https://huggingface.co/ruiconte/argus-v3), [Reader V3](https://huggingface.co/domenicor046/reader-v3),
  [Reader V4](https://huggingface.co/domenicor046/reader-v4)), which favours that column. One dotted iota of the line is too weak there to be placed, so it isn't counted.
- One letter (ρ̣ in PHerc. 0306B) has a box of 0.16 mm², so by this rule it can't be found on any surface.
- Ten more spots in PHerc. 0211, where those older models see ink but nobody has published a letter, were part of the rule too. With them it is 46, 35, 36, 38 and 38 of 67, in the order of the table.
- Three places were stacked back to front in the first test by a mistake of ours, seen and put right before any map was looked at.

[letters.json](letters.json) has every letter with its position and its ink on each surface (`letter` is null where no reading is published, `published` is false at the ten spots). The scripts of these tests aren't included.

## Counting windings

Do the numbers count right? Five tests, each with its rules written down before the run, each run once, all results as they came out, and one count made afterwards (PHerc. 1447). Where a rule was changed on the way, it
says so.

### Neighbouring sheets, PHercParis4

The organisers' spiral dataset has `relative_windings.json`: 254 chains of points across the sheets, placed by hand, 1,919 pairs of neighbours that lie one
winding apart. For every pair `pairs.py` starts layercount at the first point, unrolls a small window there and reads the difference between the two
points off the numbered sheets. A pair counts as right if the rounded difference, sign included, is the known one, and as *not covered* if one of the
points can't be read, because the tool gave up or finds no numbered faces on both sides of it.

| 1,919 pairs of neighbouring sheets | covered | right, of the covered | right, of all |
|---|---|---|---|
| **layercount** | **97 %** | **96.6 %** (95.5 to 97.6) | **93.3 %** (91.9 to 94.7) |
| organisers' winding inference, published store, read by wsm-v3-bridge | 83 % | 94.3 % (93.0 to 95.6) | 78.1 % |
| organisers' `winding_surface_model_v3`, exported and read by wsm-v3-bridge | 78 % | 94.3 % (92.9 to 95.7) | 73.8 % |

In brackets the 95 % range when whole chains are drawn at random. On the 1,542 pairs that both cover, layercount gets 97.1 % right and the published store 94.2 %, a
lead of 2.9 points (1.5 to 4.3). Each can check the other: where the two give the same number, which is at three quarters of all pairs, 99.0 % are right.

Against v3 the lead is 2.8 points on 1,448 pairs (1.1 to 4.5), but a part of it comes from the way of reading. A pair is read from the nearest ray that passes within 24
voxels, while layercount starts exactly on the first of its two points. The closer v3's ray, the better it is: 97.5 % right at the 158 pairs with a ray 4 to 8 voxels away,
93.2 % at the 689 where it is 16 to 24. On the 170 pairs that both cover with a ray within 8 voxels the lead is 1.2 points and may be none (-2.0 to 4.5). The published
store doesn't get better with closer rays.

Where layercount goes wrong: 45 or more voxels apart, so across wide gaps, only 85 % of the covered pairs are right. And its doubts mean something: by the rule that decides
what goes into `windings.json` (at most a tenth of the rules broken, six columns around agree) 79 % of all pairs would be trusted. Of those 97.4 % are right, of the
other covered ones 93.0 %.

The two others are the organisers' winding inference: the store they have published for this scroll, and their newest model `winding_surface_model_v3`. Both were read
by [wsm-v3-bridge](https://github.com/ToukoUrsin/wsm-v3-bridge) (`pairs_ownrays.csv`, MIT licence), which set up this way of scoring. Compare with care: they
come from *one* field of winding numbers for the whole scroll, layercount's from a new small slab for every pair. By that project's own account neither is
independent of these pairs: the published store was made with a model trained on this scroll, along rays from a fit that had used the pairs, and for v3 it
can't be excluded. Both exist at sparse rays only, one reason why they cover less. Whether the surface prediction that layercount works on has seen this scroll in
training isn't known here either.

**Others get more right by answering less.** [vesuvius-scrolling](https://github.com/Jashann/vesuvius-scrolling) reports 99.6 % right on 70 % of 1,502 of these pairs, [windcert](https://github.com/Raj037/windcert) 99.2 % on 59 % of the
pairs in its test part. layercount doesn't reach that: the surest 70 % of what it reads, by its own doubts, come out 98 to 99 % right (a rough check, made afterwards).

The organisers' fiber traces aren't in the table: they say which points lie on one and the same sheet, not how many sheets lie between two points.

### Several sheets from one start, PHercParis4

The spiral fit wants more than one step. So every hand-placed chain was read once more from one single start, its middle point, and all pairs of its points
within 48 voxels of that start were compared, as far as a slab reaches: 1,857 pairs in 251 chains, 1,077 of them two to seven windings apart. A point can only
be read with a numbered face on both sides, so some near the rim of the slab are not covered.

| windings apart | pairs | covered | right, of the covered |
|---|---|---|---|
| 1 | 780 | 96 % | 96.0 % (94.4 to 97.4) |
| 2 | 529 | 95 % | 92.0 % (89.0 to 94.8) |
| 3 | 302 | 93 % | 88.6 % (83.4 to 93.1) |
| 4 | 153 | 91 % | 87.8 % (79.9 to 94.6) |
| 5 to 7 | 93 | 83 % | 83.1 % (67.0 to 96.3) |
| **all** | **1,857** | **94 %** | **92.5 %** (89.1 to 95.3) |

Of the pairs whose two points pass the rule for `windings.json` (three quarters of all) 94.9 % are right (92.4 to 97.1). Of the 247 chains that could be read at all, 213
have no mistake in them. When it is wrong it has mostly missed a sheet: 99 of the 132 wrong pairs come out too small.

### Lines around the scroll, PHerc. 0332

PHercParis4 is a scroll that everybody has worked with, and PHerc. 0139 the one on which layercount was tuned. On PHerc. 0332 no setting of it was ever tried. The organisers have
traced 51 lines there by hand, about three turns each, to score their spiral fits with (`slice_lines` in the
[spiral dataset](https://dl.ash2txt.org/datasets/spiral_datasets/PHerc0332/)). Such a line stays on one sheet, so every time it comes round again it is one winding further.
`pairs.py lines` takes the points where a line crosses a ray from the scroll's axis, one in every turn: eight rays a line, at 22.5 degrees and every 45 after that. Where a
line folds back and crosses the ray more than once in a turn, the ray is left out. From there on it goes like the test above, every chain once from its middle point.

The 51 lines aren't 51 independent ones. They are cuts through only two surfaces (21 and 30 lines, one every 0.8 mm of height or less), at heights of 18 to 42 mm of the scan's 81 and 7 to 14 mm from the axis, so this is a part of the
scroll. The ranges below come from drawing the 16 pairs of a surface and a ray, each with all of its lines.

| distance of the two sheets | PHerc. 0332: pairs | layercount right, of those it reads | the model right, of those it reads | PHercParis4: pairs | layercount | the model |
|---|---|---|---|---|---|---|
| under 48 µm | 54 | 6 % of 52 | 18 % of 51 | 0 | - | - |
| 48 to 77 | 162 | 57 % of 162 | 73 % of 157 | 18 | 72 % of 18 | 94 % of 18 |
| 77 to 115 | 199 | 91 % of 196 | 93 % of 187 | 176 | 97 % of 174 | 91 % of 171 |
| 115 to 154 | 140 | 97 % of 139 | 98 % of 121 | 351 | 99 % of 345 | 95 % of 335 |
| 154 to 192 | 105 | 98 % of 105 | 82 % of 88 | 316 | 100 % of 314 | 96 % of 292 |
| 192 to 240 | 79 | 84 % of 79 | 72 % of 64 | 337 | 98 % of 330 | 96 % of 301 |
| 240 to 384 | 98 | 78 % of 97 | 56 % of 71 | 523 | 95 % of 488 | 94 % of 388 |
| 384 µm and more | 22 | (4 of 7) | 9 % of 11 | 198 | 89 % of 185 | 88 % of 83 |
| **all** | 859 | 79 % of 837 | 77 % of 750 | 1919 | 97 % of 1854 | 94 % of 1588 |

In all, layercount reads 97 % of the neighbours and gets 78.6 % of them right (95 % range 71.8 to 85.1), the model reads 87 % and gets 76.5 % right (72.2 to 80.6). On the 737 pairs that both read they are
level: 0.1 points less for layercount (from 5.5 less to 5.4 more). The two surfaces point in opposite directions, 8.5 points behind on one and 5.4 ahead on the other. Two windings apart layercount gets
265 of 436 right (61 %), three apart 25 of 48. 211 of 401 chains have no mistake.

What decides is the distance of the sheets. Less than 77 µm apart, two often come out as one, at 118 of 214 pairs for layercount and at 85 of 208 for the model, which is 14.6 points ahead there (7.6 to 18.8).
(54 of these pairs are less than 48 µm apart, thin for a sheet of papyrus, and both tools get nearly all of those wrong.) More than 192 µm apart, both tend to find one too many, layercount at 37 of 183, the model at 59
of 146. layercount is 14.5 points ahead there, but that isn't sure (from 2.3 less to 30.2 more). In between 94.5 and 91.9 % are right.
From 115 to 192 µm layercount does about as well as in PHercParis4 (97.5 against 99.4 %), closer together and further apart worse; and of the closest sheets PHercParis4 has hardly any, 18 pairs of 1,919 against 216 of 859.

As in PHercParis4, the model may lose something by the distance of its rays. Where one passes within 8 voxels of both points (191 pairs), it gets 74.9 % right, and layercount is 6.3 points behind (from 13.7 less to 1.1 more); more
of these pairs are pressed together, 39 % against 28 %. Within 8 to 16 voxels it is 78.6 % (412 pairs), beyond that 72.8 % (147). layercount has the advantage here that it starts exactly on a point of the line.

A `windings.json` only holds points that came out on different sheets. Of such pairs (one to three apart) 82 % are right where its rule of trust lets them through (974), 71 % of the others. And of the neighbours less than 77 µm apart that
pass the rule only half came out as two sheets (87 of 180). So the rule helps little in this scroll. 

Looked at afterwards: the two go wrong at partly different pairs. Where both put the points on different sheets and give the same number, one to three apart, 85 % are right (664 of 780), against 80 % for layercount alone and 78 %
for the model alone (its steps added up). In PHercParis4, one to seven apart, it is 97 % (1,263 of 1,303) against 93 and 84 %. So where both are at hand, what they agree on is the safer input for a fit.

The model is the organisers' `winding_model_9um`, in the form of the [ray store](https://github.com/praysimanjuntak/windcon/releases/tag/annotation-free-0332) that windcon has made and published for this
scroll, read with the script of wsm-v3-bridge (the nearest ray within 24 voxels). By [windcon's account](https://github.com/praysimanjuntak/windcon) this model hasn't seen the scroll in training; windcon
found 78.6 % on 411 pairs of the same lines, with the same faults in narrow and wide gaps. Whether the surface prediction that layercount works on has seen it, isn't known here.

### The files as they come, PHerc. 0139

`windings.json`, written by the released package at the 12 places of PHerc. 0139 with its default settings, against the published windings w023 to w059.

**When this test was made the files held whole chains, from the innermost sheet of a slab to the outermost. Now they hold every step from one sheet to the next as a pair of
its own.** The spiral fit takes a chain as a whole as soon as one of its points lies on no patch (`pcl_views.py` there), and behind a wrong step all numbers of a
chain are off. So for the files as they are now, the share of right *steps* counts; the other numbers are those of whole chains.

The number in the name of a published winding can't be taken as it is. Most are pieces of 360 to 430 degrees that go on where the next one has begun, on the
same sheet, and w035 and w050 are only parts of a turn. So every node gets a number that runs on along the sheet, from its piece's number and the angle around the
published axis. At 30 of the 36 joints two pieces overlap clearly on the same sheet; at the others the spacing of the sheets fits, except between w046 and w047,
where a sheet lies that nobody has published. w046 itself lies on the sheet of w045 nearly everywhere and is left out. Parts of others do that too (w042 on w041), so
a pair of points has a certain difference only if every winding between them is published there and lies apart from the others. [chains.py](chains.py) has the
details.

After the file of the first place (0139_08) had been looked at, and before any other, the rule of this test was changed twice and layercount once:

- At first the names were taken as they are. That called the count wrong wherever w051 carries on along the sheet on which w050 ends.
- Then w046 was left out, two points of a chain on the same known sheet were made to count as wrong, the angle of a node was taken nearest to that of its
  column, and the two numbers below the first one were added: all pairs whose points have a known winding, and how many can't be judged.
- The file showed that layercount often skips a number over a wide empty gap. Now a chain ends there and a new one begins.

So the other 11 places are given on their own as well, and so are all files as they were before that last change.

| `windings.json` of | certain pairs | right | chains without a mistake | right, of all pairs whose points have a known winding | not judged |
|---|---|---|---|---|---|
| all 12 places | 11,386 | 90.0 % (85.6 to 93.6) | 1,075 of 1,320 | 84.7 % of 12,983 | 45 % |
| the 11 that hadn't been looked at | 10,029 | 89.0 % (84.3 to 92.6) | 960 of 1,195 | 83.5 % of 11,474 | 47 % |
| all 12, before the last change | 11,637 | 88.7 % (84.5 to 91.9) | 1,014 of 1,305 | 83.5 % of 13,307 | 46 % |
| the 11, before the last change | 10,214 | 88.0 % (83.4 to 91.5) | 914 of 1,186 | 82.5 % of 11,730 | 47 % |

In brackets the 95 % range when places are drawn at random. Of the 4,411 steps from one point of a chain to the next 94.1 % (91.4 to 96.3) are right. All 12 places by distance:

| windings apart | certain pairs | right |
|---|---|---|
| 1 | 4,174 | 98.6 % (97.6 to 99.3) |
| 2 | 3,039 | 91.7 % (88.2 to 94.6) |
| 3 | 2,037 | 87.0 % (80.8 to 91.6) |
| 4 | 1,218 | 81.4 % (71.6 to 88.4) |
| 5 and more | 914 | 63.1 % (50.4 to 74.1) |
| on one sheet by the published surfaces, not by layercount | 4 | 0 |

PHerc. 0139 is also the scroll on which the settings of the three tests above were chosen (a window of 8 x 8 mm, 2 passes), on 182 other pairs of points on neighbouring
published windings. Of the 152 that were covered and are certain, 144 came out right (95 %).

### A crumpled scroll, PHerc. 1447

This was counted after everything else, on files that were there already. Three windings of PHerc. 1447 are published, w058, w060 and w062, and between each and the next lies one more sheet. The names say so, and so does the
organisers' prediction, taken by itself: along 8,513 straight lines from one to the next, all with a predicted face at both ends, it shows one more in between on 72 %, none on 27 % and several on 1 %. So the files from the nine places of the test can be checked there. A point counts as on a
published winding if it lies within 5 voxels of it. That matters, because the sheets are only about 14 voxels apart: with 3 voxels 87 % of the pairs two apart are right, with 7 it is 67 %.

| known to be | pairs | right | one too few | one too many |
|---|---|---|---|---|
| 2 apart | 796 | 613 (77 %) | 152 | 31 |
| 4 apart | 239 | 180 (75 %) | 48 | 1 |

The places differ much. At six of them 88 % of the pairs two apart are right (546 of 622), at the other three 39 % (67 of 174). Those are 1447_03, 06 and 09, side by side where many sheets touch, and the prediction mostly shows no sheet in
between there (none on 72 % of the lines, against 18 % at the six). A sheet that is missing over a wide stretch can't be counted.

At these three the code of that time had also taken the back for the front, so all signs were reversed, and they were turned round for this count. That can't happen without a warning any more: where the scroll's axis isn't known, no
windings are written. Run again with the scroll's real middle, the three got all signs right, but only 47 % of the pairs two apart (88 of 189) and 12 % of those four apart (8 of 65).

### All over a scroll, PHerc. 0139

`layercount-windings` with its default settings, one run, judged like the files above. The places are drawn at random at 12 heights, so they aren't where somebody has unrolled
the scroll with success. Before the run we had set a bar for publishing such files of other scrolls: 90 % of all pairs within the chains. It came to 79 %, so there are none.

It looks for 120 places and found 108 (few suitable squares near the top); at 8 of them it wasn't clear which way is outwards. The other 100 gave 7,063 steps from one sheet to the next, in 1,506 chains; at 26 places something could be judged.

- **Steps: of the 834 whose two points have a known winding 93.8 % (91.2 to 96.0) are right.** This is the number for the file as it is now.
- All pairs within the whole chains: of 2,257 with known windings 78.7 % (72.0 to 85.4), because behind a wrong step everything is off by one. 90 % can't be judged, a point of them is at no published sheet or at an unclear one.
- Of 1,958 pairs whose difference is certain 85.8 % (79.2 to 91.9). 268 of 330 chains have no mistake. By distance:

| windings apart | certain pairs | right |
|---|---|---|
| 1 | 795 | 98.0 % (96.1 to 99.3) |
| 2 | 515 | 89.5 % (84.3 to 93.6) |
| 3 | 308 | 81.5 % (73.5 to 88.7) |
| 4 | 184 | 67.9 % (54.8 to 82.4) |
| 5 and more | 156 | 41.0 % (24.1 to 65.9) |

```sh
python pairs.py run relative_windings.json paris4.csv --scroll Paris4 --umbilicus umbilicus.json --window 8 --passes 2 --jobs 4
python pairs.py table paris4.csv --others pairs_ownrays.csv
python pairs.py run relative_windings.json whole.csv --scroll Paris4 --umbilicus umbilicus.json --window 8 --passes 2 --jobs 4 --whole
python pairs.py lines slice_lines_folder lines.json --scroll 0332
python pairs.py run lines.json lines.csv --scroll 0332 --window 8 --passes 2 --jobs 4 --whole && python pairs.py table lines.csv --apart 0 8 12 16 20 25 40 inf
python chains.py work/work/ours/0139_*/windings.json                     # after run.py work ours; pairs only, the whole chains were judged with the version before
layercount-windings --scroll 0139 --out all.json && python chains.py all.jsonl
```

The two input files of PHercParis4 are in the [spiral dataset](https://dl.ash2txt.org/datasets/spiral_datasets/PHercParis4/).

### Do the pairs make a spiral fit better?

**Not measurably, in the one place where we tried.** The organisers' [fitter](https://github.com/ScrollPrize/villa/tree/main/spiral-fitting) (villa `5a4388f`) unrolled z 4500 to 6000 of PHerc. 0139 from its tracks and normals alone, with the settings that
[windcon](https://github.com/praysimanjuntak/windcon) uses for such a comparison, 30,000 steps: twice without and twice with the pairs that `layercount-windings --between 4500 6000` finds there (8,350, of which 7,624 have both ends inside the stretch), everything else at the fitter's defaults. The judge is
windcon's too: 67,579 pairs of points on neighbouring published windings (w023 to w059), which a good fit should count as one winding apart.

| Fit | counted as one | as none | as two or more | published windings kept within one |
|---|---|---|---|---|
| without our pairs, seed 1 | 72.8 % | 10.2 % | 17.0 % | 15 of 37 |
| without, seed 2 | 75.1 % | 9.3 % | 15.6 % | 13 of 37 |
| with our pairs, seed 1 | 76.1 % | 7.7 % | 16.3 % | 12 of 37 |
| with, seed 2 | 74.7 % | 7.6 % | 17.7 % | 11 of 37 |

The rule was written down before the runs: better only if both fits with the pairs beat both without by more than those two differ from each other. They don't, so by that rule
the result is inconclusive. The two fits without the pairs already differ by 2.3 points, and both lie below the 76.9 % (14 of 37) that windcon reports for its own fit without extra input, on a slightly different sample of 66,843 pairs. By default the
fitter draws only about 13 of our pairs a step for a stretch this short. It is one stretch of the scroll that layercount was tuned on, with the scroll's axis and winding sense given, and it wasn't compared with adding hand-placed windings or fibres.

## What this doesn't show

- It is a test of pieces of 20 x 20 mm, not of whole scrolls.
- The known surfaces are where people succeeded, so these are not the worst parts of the scrolls: [spots picked in another way](#twelve-spots-that-somebody-else-picked) came out much worse. PHerc. 0358 and 1447 give an idea of
  crumpled ones.
- GrowPatch is built to be steered by a person, who sees the mistake and corrects it. Here nobody steers either tool.
- A part of the emptiness is not the methods' fault: where the prediction has a hole, neither tool has anything to go by.

## Do it again

On Linux, with an unpacked VC3D for the GrowPatch part (the build used here is kept in the
[archive](https://github.com/ScrollPrize/villa/releases/tag/vc3d-archive-latest-494515643); `./VC3D-....AppImage --appimage-extract` unpacks it):

```sh
python prepare.py work                                                  # the known surfaces around the places, from public files
python run.py work ours
python run.py work grow --vc3d squashfs-root/AppRun                     # likewise growanchor, growlock, growlockanchor
python score.py work work/scores.json grow growanchor growlock growlockanchor ours
python tables.py work/scores.json
python charts.py work/scores.json work
python gallery.py work 0139_01 0139_01.jpg --methods grow ours          # a side-by-side picture (looks up the numbers in work/scores.json)
```

`charts.py` needs Matplotlib (`pip install matplotlib`). For the [46 more clicks](#46-more-clicks-in-three-scrolls)
put the list under `places` in [more.json](more.json) into a file `work/places.json` in a new folder before `prepare.py`, run `ours` and `growanchor`, and score with the usual offsets of the test, which stand in [scores.json](scores.json) (`score.py` would work out new ones).

`prepare.py` was written after the test and gives the same known surfaces to the last digit. Of the 7.6 million points where it was asked whether
the known surface lies clearly on one face, 2,170 (0.03 %) come out differently, all at the rims of holes. The script that cut the windows out of
the HerculeX sheets isn't included. GrowPatch works with several threads and doesn't give exactly the same surface every time.
