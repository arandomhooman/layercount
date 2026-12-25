# layercount

**Click one point on a sheet of papyrus, in any of 36 public scrolls, and get that sheet back flat, ready for VC3D.** A tracer follows that one sheet, and where two
sheets touch it can climb onto the other. layercount numbers *all* the sheets around the click at once, so that every connection is checked against those around it,
then takes out the one you clicked and lays it flat.

![Above, a cut through the scan in which every sheet around the click has a colour and a number; below, the clicked sheet laid flat](docs/example.jpg)

*What one click in PHerc. 0139 gives: the [example below](#try-it).*

- **One sheet, or its neighbours too.** They come out upright, as `tifxyz` surfaces for VC3D (tried with its own renderer). `--layers -1 1` adds the sheets before and behind.
- **Windings for the spiral fit.** Where the scroll's axis is known (built in for 12 scrolls, or give it), a run also writes pairs of points on neighbouring sheets, in the form that the fit takes. Of 1,919 hand-marked pairs in PHercParis4 it reads 97 % and gets 96.6 % of those
  right (the organisers' winding inference: 83 and 94.3 %). Where sheets are pressed together, both are much worse ([more](#counting-windings)).
- **Letters show on it.** An ink model finds 30 of 57 known letters and signs on layercount's sheets, 31 on GrowPatch's and 40 on the
  published surfaces ([picture](#letters-on-a-one-click-sheet)).
- **Tested against VC3D's GrowPatch** at 50 places whose surface is known: level with the best of its four settings in how much of the right sheet it gets
  (63 % of the window against 62 %), and more often a piece that is at least 90 % right (31 against 22). [The test, with its losses](#how-well-it-works).
- **No GPU, no training, no annotations.** The example below takes 5 minutes on a fast computer with 4 cores and 15 on Colab's free machine, download included. The scan is streamed from the open data.

It gives pieces of a few square centimetres, not whole scrolls, and it can be wrong: [where it fails](#where-it-fails), [which tool when](#which-tool-when).

## Try it

In the browser, on Colab's free machine: [try_it.ipynb](https://colab.research.google.com/github/arandomhooman/layercount/blob/main/try_it.ipynb) (about 15 minutes).
Or on Linux or Windows, with Python 3.12 or 3.13:

```sh
pip install "layercount[fast] @ https://github.com/arandomhooman/layercount/archive/refs/heads/main.zip"
layercount --scroll 0139 --seed 3436 4509 5373 --out out
```

It fetches about 560 MB for this example and needs less than 3 GB of memory. **The seed** is a point on the sheet you want, x y z in voxels of the full-size
scan. In VC3D: Ctrl + click on the sheet, then *Copy* beside the *Focus* field, and paste. Take it from [the scan that layercount reads](docs/method.md#the-scans-it-reads),
not from one of those rebuilt on 23 December. `--scroll` knows all 36 public scrolls that have the
organisers' surface prediction `surface-m7`, one scan of each; [other volumes](docs/method.md#your-own-volumes) work too. `out/0139_3436_4509_5373/` then holds

| File | What it is |
|---|---|
| `x.tif` `y.tif` `z.tif` `meta.json` | the flat sheet as a `tifxyz` surface for VC3D (*File → Stores → Import from Folder*) and its tools |
| `flat.png` | the scan just under the sheet, laid flat |
| `cross_section.png` | the scan's own XY slice at the seed with the line of the surface in it |
| `layers.png` | a cut through the scan with every sheet in its own colour |
| `windings.json` | pairs of points on neighbouring sheets, for the spiral fit (only where the scroll's axis is known) |

**Look at `flat.png` and `cross_section.png` before you trust it.** In `flat.png`, fibres that run through without a break mean that it stays on *one* sheet; in
`cross_section.png` you see whether that is *yours*, the one that you clicked. If it isn't, click again half a millimetre further along the sheet.

**Front or back?** That follows from the scroll's axis, which is published for [12 of the 36 scrolls](docs/method.md#front-or-back). In the others the middle of the scan stands in for it, and
where that is wrong, `flat.png` shows the back, with the writing mirrored. Give the scroll's middle at the height of the seed (`--centre X Y`) to be sure, and to get a `windings.json` there too.

```sh
layercount --scroll 0139 --seed 3436 4509 5373 --layers -1 1              # the sheets before and behind it as well
layercount --scroll 0139 --seed 3436 4509 5373 --size 40 60 --passes 30   # height and width in mm; one pass for every 2 mm
```

[How it works, and how to call it from Python](docs/method.md)

## How well it works

**The test.** 50 places in five scrolls whose surface is known: published by a prize-winning team, or as finished segments in the open data. A fixed
rule picked the places and the settings were written down before the first run. Every method gets the same single click and the same surface prediction,
and nobody corrects anything. What counts is a window of 20 x 20 mm, there only where the right answer is certain, which is about half of it.
[Everything about it, and how to repeat it](bench/README.md)

![The same click in GrowPatch and in layercount: the flat sheet with its fibres, right and wrong parts, and the slice of the scan](docs/side_0139_02.jpg)

The same click in both tools: 95 % right with layercount, 44 % with GrowPatch with the seed held. **This is the best case:** of the places where both start on the right sheet the one with
layercount's largest lead (PHerc. 0139, a scroll that it was tuned on). On average the two are level, and [the losses](#side-by-side) are shown too.
*Top: the scan just under each surface, all three laid out like the known one on the left, so that they can be compared spot by spot. Middle: green lies on the right sheet, orange on another, black is empty, dark
can't be judged. Bottom: the scan's own XY slice with the line of each surface in it.*

| ![Shares of the window on the right sheet, on another sheet, and empty](docs/shares.png) | ![Every place as a dot](docs/places.png) |
|---|---|

| 50 places, one click each (means, or numbers of places) | GrowPatch | … seed held | … merger lock | … both | **layercount** |
|---|---|---|---|---|---|
| judged part of the window on the right sheet | 54 % | 62 % | 49 % | 59 % | **63 %** |
| on another sheet | 30 % | 22 % | 33 % | 23 % | **17 %** |
| empty | **16 %** | 17 % | 19 % | 18 % | 20 % |
| of the area it draws, right | 60 % | 70 % | 55 % | 67 % | **75 %** |
| clean pieces (at least 90 % of that is right) | 17 | 22 | 12 | 16 | **31** |
| places where it starts on the right sheet | 33 | **47** | 33 | 45 | 41 |
| largest unbroken right piece (2.0 cm² possible) | 1.17 cm² | 1.37 cm² | 1.06 cm² | 1.30 cm² | **1.41 cm²** |
| slips onto another sheet, per place | 2.0 | 2.4 | 2.1 | 2.2 | **1.6** |

*Clean* means that at least 90 % of what was drawn in the window is on the right sheet. A *slip* is a separate patch of at least 1 mm² on another one.

**Against GrowPatch with the seed held it is level.** On average layercount has 1.7 points more of the window on the right sheet (95 % range −2.6 to +6.6) and 4.8 fewer on another
one (0.1 to 9.9; with GrowPatch run again 4.6, −0.4 to 9.8). It is better at 14 places, the same at 25 and worse at 11, and in the three scrolls where none of its settings was tried out neither difference is sure.

**Its pieces are more often clean.** At 9 places only its piece is, at none only GrowPatch's; with GrowPatch run again at 10 and at none. Clean isn't complete: it leaves more of the window empty, 20 against
17 %. And two cautions: this measure was added when the results of layercount and of plain GrowPatch had been seen, and in the three scrolls where nothing was tried out it is 10 against 6 of 26, too few to be sure
([more on it](bench/README.md#what-is-counted)).

**Slips are no sure lead.** 1.6 a place against 2.4, but 2.0 when GrowPatch was run again.

**As a second opinion.** Where layercount and GrowPatch with the seed held agree, on 62 % of the judged window, 89 % is right: 99 % in PHerc. 0211, 65 % in 1447. Where they lie apart, layercount is right on
44 % and GrowPatch on 26 %. (Looked at after the test.)

**A tip for GrowPatch that came out of this: hold the seed.** What GrowPatch is set to matters more than which of the two tools one takes. With `"seed_anchor_xyz": [x, y, z]`, the seed once more, in its
parameter file it gets 8.2 points more on the right sheet (2.5 to 15.2) and 8.5 fewer on another one (2.7 to 15.5), and starts on the right sheet at 47 places instead of
33. That is [Chase Hendrick's addition](https://github.com/ScrollPrize/villa/pull/2063). It is off by default, and VC3D's menu item *Create Segment (GrowPatch)* can't set it in its default mode, so it takes the command
line. [The merger lock](https://github.com/ScrollPrize/villa/pull/2900) didn't help at these places.

**A sheet from work on the whole scroll**, where there is one (29 places): the best winding of the published HerculeX sheets gets 65 % right, layercount 56 %, GrowPatch with the seed held 56 %.

**Larger pieces.** In three windows of 40 x 40 mm, four times the area, layercount gets 82 % right and puts 5 % on another sheet, GrowPatch with the seed held 76 and 11 %. The largest
unbroken right piece has 12.5 cm². Three places are too few to say which is better there ([table](bench/README.md#larger-pieces)).

### Letters on a one-click sheet

57 letters that other people found lie inside the test's windows, in four of the scrolls: 27 with a published reading, 10 marked signs and 20 spots on ink labels. One ink model, [Reader V5](https://github.com/DomRusso2/reader-v5),
read the published surfaces, and then the tools' own flat sheets (mirrored first where one had come out from the back, 3 of 22 for layercount and 14 of 22 for GrowPatch). It finds 40 of the 57 on the
published surfaces, 30 on layercount's sheets from one click and 31 on GrowPatch's with the seed held (by chance it would be about 9, 5 and 7), so this doesn't tell the two apart.

Both tools lose letters mostly where they have a hole or lie on another sheet: where layercount is on the right one, 29 of 38 are found, and 28 of the same 38 on the published surfaces; for GrowPatch it is 31 and 31 of 39.
layercount's sheets also come out upright, so that lines of text run roughly level ([rules, table, details](bench/README.md#letters)).

![One line of PHerc. 0306B as the ink model reads it on the published surface, on GrowPatch's own flat sheet and on layercount's](docs/letters.jpg)

*Part of the line in PHerc. 0306B that Liam Warner and Nicola Bodill won a First Letters Prize with. A rule picked the place: the one with the most letters found on the published surface. The tools' sheets are only turned so that the line runs level.
At the upper right layercount's has a hole.*

### Side by side

In every scroll the place where layercount is furthest ahead of GrowPatch, and the one where it is furthest behind. At the middle one of all 50 places the difference is +0.3 points, so a typical pair looks much alike. Click for full size.

| PHerc. | furthest ahead | furthest behind |
|---|---|---|
| **0211** | 0211_11: layercount 40 % right, GrowPatch 10 %<br>[![0211_11](docs/side_0211_11.jpg)](docs/side_0211_11.jpg) | 0211_01: layercount 64 % right, GrowPatch 64 %<br>[![0211_01](docs/side_0211_01.jpg)](docs/side_0211_01.jpg) |
| **0358** | 0358_01: layercount 78 % right, GrowPatch 8 %<br>[![0358_01](docs/side_0358_01.jpg)](docs/side_0358_01.jpg) | 0358_08: layercount 5 % right, GrowPatch 31 %<br>[![0358_08](docs/side_0358_08.jpg)](docs/side_0358_08.jpg) |
| **0306B** | 0306B_08: layercount 69 % right, GrowPatch 59 %<br>[![0306B_08](docs/side_0306B_08.jpg)](docs/side_0306B_08.jpg) | 0306B_09: layercount 83 % right, GrowPatch 97 %<br>[![0306B_09](docs/side_0306B_09.jpg)](docs/side_0306B_09.jpg) |
| **1447** | 1447_01: layercount 80 % right, GrowPatch 74 %<br>[![1447_01](docs/side_1447_01.jpg)](docs/side_1447_01.jpg) | 1447_02: layercount 1 % right, GrowPatch 44 %<br>[![1447_02](docs/side_1447_02.jpg)](docs/side_1447_02.jpg) |
| **0139** | 0139_02: layercount 95 % right, GrowPatch 44 %<br>[![0139_02](docs/side_0139_02.jpg)](docs/side_0139_02.jpg) | 0139_04: layercount 62 % right, GrowPatch 83 %<br>[![0139_04](docs/side_0139_04.jpg)](docs/side_0139_04.jpg) |

### One click in each of the 31 other scrolls

One run each with the default settings, nothing left out, nothing checked against a known surface: judge by the fibres, and by the middle 8 mm of the scan's
slice below each piece, with the line of the surface in it. [A rule](bench/tour.py) picked the spots, and it picks rather easy ones.

[![31 flat pieces of papyrus from 31 scans, each with a slice of the scan](docs/tour.jpg)](docs/tour.jpg)

All 31 gave a surface, 4.2 cm² in the middle (1.0 to 4.8). Two went plainly wrong: in PHerc. 0268 the line loops and branches, in PHerc. 0191 it crosses a gap into other sheets. The log warns of a slip at 0268, 0490B, 0813, Paris 4, not at 0191. The pieces are among the downloads of the [release](../../releases).

### Counting windings

Do the numbers count right? People have marked neighbouring sheets in PHercParis4, and in PHerc. 0332 they have traced lines around the scroll, which lie one sheet further
each time they come round. One run, with settings chosen on another scroll; beside it the organisers' winding inference on the same pairs:

| neighbouring sheets | pairs | layercount reads | right, of those | winding inference reads | right, of those |
|---|---|---|---|---|---|
| **PHercParis4** | 1,919 | 97 % | **96.6 %** | 83 % | 94.3 % |
| **PHerc. 0332** | 859 | 97 % | 78.6 % | 87 % | 76.5 % |
| … less than 77 µm apart | 216 | 99 % | 44.9 % | 96 % | 59.1 % |
| … 77 to 192 µm | 444 | 99 % | 94.5 % | 89 % | 91.9 % |
| … more than 192 µm | 199 | 92 % | 79.8 % | 73 % | 59.6 % |

On the pairs that both read, layercount is 2.9 points ahead in PHercParis4 and level in PHerc. 0332. Others answer fewer of the pairs in PHercParis4 and get more
of those right: [vesuvius-scrolling](https://github.com/Jashann/vesuvius-scrolling) reports 99.6 % of 70 %, [windcert](https://github.com/Raj037/windcert) 99.2 % of 59 %. (Winding inference as read by
[wsm-v3-bridge](https://github.com/ToukoUrsin/wsm-v3-bridge), and from [windcon](https://github.com/praysimanjuntak/windcon)'s store. Its newer model, the rules and the
ranges are in the [bench text](bench/README.md#counting-windings). The organisers' fiber traces can't be scored on this: they say what lies on the same sheet, not how many sheets lie
between two points.)

Across several sheets the mistakes add up: two sheets from the start 92 % are right in PHercParis4, 61 % in PHerc. 0332. In the files of 12 places of PHerc. 0139, the scroll on which the settings were chosen,
94 % of the 4,411 pairs that can be checked are right.

## For the spiral fit

The organisers' [spiral fit](https://github.com/ScrollPrize/villa/tree/main/spiral-fitting) takes, among other things, patches and relative windings: points of
which one knows how many windings lie between them. A run of layercount gives both. The flat sheet is a patch, and `windings.json` holds pairs of points on
neighbouring sheets, found on a line across the sheets for every 2 x 2 mm. For that the scroll's axis has to be known: where none is published, give it as `--umbilicus umbilicus.json`,
the file that the fit needs as well. The fit's import tool (from
[vc_object_store](https://github.com/ScrollPrize/villa/tree/main/vc_object_store)) takes the two as they are:

```sh
vc_object_ingest --db dataset.vcobj --author $USER --volume-uuid 20250728140407 --scale-factor 1 \
  --surface out/0139_3436_4509_5373 --point-collections out/0139_3436_4509_5373/windings.json
```

`layercount-windings` does the same all over a scroll, without a click (as [autowind](https://github.com/CanadaApollo6/vesuvius-spiral-chains) and
[cohomowind](https://github.com/ybkim95/cohomowind) do in other ways). It picks up to 120 places at 12 even heights by a rule, numbers a window of 8 x 8 mm at
each, and writes all the pairs into one file. It needs the scroll's axis too:

```sh
layercount-windings --scroll 0139 --out 0139.json      # 108 windows, 12 minutes on 8 threads (4 cores)
```

**Check these files before you use them.** In PHerc. 0139, on which layercount was tuned, that gave 7,063 pairs. Published sheets allow a check of 834 of them, and
94 % are right. In two scrolls where nothing was tuned it is less: 79 % of neighbours in PHerc. 0332, 77 % of points two sheets apart in PHerc. 1447. The files don't show which ones are wrong, so give them a low weight in a fit and leave out
places where sheets are pressed together. Whether they make a fit better has not been tried. Others have tried automatic ones of their own:
[autowind](https://github.com/CanadaApollo6/vesuvius-spiral-chains)'s, made from a surface mask as well, helped much in PHerc. 1667 and did harm in PHercParis4, where sheets touch;
[windcon](https://github.com/praysimanjuntak/windcon)'s had mixed results.

## Where it fails

At 10 of the 50 places less than a fifth of the window came out right.

- **The first millimetre.** Where sheets touch at the seed, the wrong one may be taken: at 9 of the 50 places the surface starts on another sheet than
  the known one, mostly without a warning in the log. GrowPatch with the seed held does so at 3 (5 when it was run again), so try that one there.
- **Sheets pressed together, and wide gaps.** Two sheets less than about 80 µm apart often come out as one, in PHerc. 0332 more than half of them. More than 200 µm
  apart it sometimes counts a sheet that isn't there, at a fifth of the places in that scroll.
- **From the back.** In the two scrolls of the test without a published axis the page shows the back of the sheet at 5 of 18 places, so writing would be mirrored. With the
  scroll's middle given (`--centre`) all five show the front. At the other 32 places it never happens.
- **Sharp folds.** Where a sheet turns by 90 degrees within a millimetre or two, the surface ends or slips to the next sheet. The worst place of the test ([1447_02](#side-by-side)) has its seed right at such a fold.
- **Crumpled scrolls.** In PHerc. 0358 and 1447, where the prediction is often wrong, only about half of the window comes out right (52 and 43 %).

## Which tool when

By their own descriptions; the only one of these that we have run is GrowPatch.

| You want | Try |
|---|---|
| one sheet at one point, without a GPU | layercount, or VC3D's GrowPatch with the seed held |
| a GrowPatch patch put back on its sheet | [vesuvius-sheet-reseat](https://github.com/hayasheesh/vesuvius-sheet-reseat) (GPU) |
| every sheet in a box | [HoloLock](https://github.com/HassamGani/hololock) |
| a whole scroll | [HerculeX](https://github.com/adambetka2/HerculeX) |
| fewer, but surer windings for a fit | [vesuvius-scrolling](https://github.com/Jashann/vesuvius-scrolling), [windcert](https://github.com/Raj037/windcert) |

---

Written by team Hooman with Claude Code. MIT licence; [work of others in it](THIRD_PARTY.md), [what it builds on](docs/method.md#what-it-builds-on). The
scans in the pictures belong to EduceLab and the Vesuvius Challenge (CC BY-NC 4.0).
