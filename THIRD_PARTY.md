# Work of others in this repository

`layercount/slab.py` and `layercount/layer.py` follow ideas and the general course of `method/scripts/extension_2/pile.py` in
[l-pommeret/PHerc0358-first-letters](https://github.com/l-pommeret/PHerc0358-first-letters): straighten a slab of the CT along a guide surface, read
the slope of the layering in it, and carry a surface along these slopes, held where it is known. The code was written anew. Its licence:

```
MIT License

Copyright (c) 2026 The Greek Library Team

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY,
FITNESS FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE
AUTHORS OR COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER
LIABILITY, WHETHER IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM,
OUT OF OR IN CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE
SOFTWARE.
```

[PyMaxflow](https://github.com/pmneila/PyMaxflow), which the extra `fast` installs, is under the GPL. Nothing of it is in this repository, and layercount
runs without it: scipy then makes the cuts, more slowly.

The letters test (`docs/letters.jpg`, `bench/letters.json`) shows what the ink model [Reader V5](https://github.com/DomRusso2/reader-v5) by Domenico Russo reads (code MIT, weights
CC BY-NC 4.0). Nothing of the model is in this repository. The letters are other people's finds: PHerc. 0306B by Liam Warner and Nicola Bodill
([repository](https://github.com/SirProdigle/pherc0306b-first-letters), data CC BY-NC 4.0), PHerc. 0211 by Priyank Aranke and the Vesuvius Challenge papyrology team
([announcement](https://scrollprize.substack.com/p/first-letters-emerge-from-pherc-211); their positions come from the published ink maps of
[Argus V3](https://huggingface.co/ruiconte/argus-v3) by ruiconte and of [Reader V3](https://huggingface.co/domenicor046/reader-v3) and [Reader V4](https://huggingface.co/domenicor046/reader-v4) by Domenico Russo, models
under MIT), PHerc. 0358 by The Greek Library Team (the entry named above), and in PHerc. 1447 the
[ink labels](https://huggingface.co/datasets/YoussefMoNader/ink-8um-pherc1447-surfaces) published by Youssef Nader (CC BY-NC 4.0).

The pictures in `docs/` show small parts of the CT scans of the [Vesuvius Challenge](https://scrollprize.org) and EduceLab, which are under
CC BY-NC 4.0, and surfaces from the open data and from the entry named above.
