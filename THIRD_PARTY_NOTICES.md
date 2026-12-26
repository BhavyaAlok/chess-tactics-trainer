# Third-party notices

## Puzzle data

The puzzle positions, solutions, ratings, and themes in `data/packs/` are derived
from the Lichess puzzle database, published by Lichess under **CC0 1.0**
(public domain dedication).

- <https://database.lichess.org/#puzzles>
- <https://huggingface.co/datasets/Lichess/chess-puzzles>

The build sample, seed, and SHA-256 are recorded in `data/packs/manifest.json`.

## cm-chessboard

Vendored under `app/static/vendor/cm-chessboard/` (version 8.15.8).

Copyright (c) Stefan Haack (<https://github.com/shaack/cm-chessboard>)

MIT License

Permission is hereby granted, free of charge, to any person obtaining a copy of
this software and associated documentation files (the "Software"), to deal in
the Software without restriction, including without limitation the rights to
use, copy, modify, merge, publish, distribute, sublicense, and/or sell copies of
the Software, and to permit persons to whom the Software is furnished to do so,
subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

THE SOFTWARE IS PROVIDED "AS IS", WITHOUT WARRANTY OF ANY KIND, EXPRESS OR
IMPLIED, INCLUDING BUT NOT LIMITED TO THE WARRANTIES OF MERCHANTABILITY, FITNESS
FOR A PARTICULAR PURPOSE AND NONINFRINGEMENT. IN NO EVENT SHALL THE AUTHORS OR
COPYRIGHT HOLDERS BE LIABLE FOR ANY CLAIM, DAMAGES OR OTHER LIABILITY, WHETHER
IN AN ACTION OF CONTRACT, TORT OR OTHERWISE, ARISING FROM, OUT OF OR IN
CONNECTION WITH THE SOFTWARE OR THE USE OR OTHER DEALINGS IN THE SOFTWARE.

## Additional 3D piece sets (`walnut`, `deco`)

Compressed packed binary meshes and resized JPEG PBR textures under
`app/static/vendor/chess3d/`, converted from:
- *3D Chess Sets Pack 1* — Art Deco set (`deco`)
- *3D Chess Pieces Pack (low-poly LOD)* — Boxwood & Walnut Staunton (`walnut`)

Both generated with polyy.ai and released under **CC0 1.0 Universal**
(Public Domain Dedication) — <https://creativecommons.org/publicdomain/zero/1.0/>

## Three.js

Vendored under `app/static/vendor/three/` (version 0.169.0).

Copyright © 2010-2024 three.js authors (<https://threejs.org/>)

MIT License

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in
all copies or substantial portions of the Software.

## Staunton 3D chess pieces

Packed binary meshes at `app/static/vendor/staunton/` converted from
`clarkerubber/Staunton-Pieces` (<https://github.com/clarkerubber/Staunton-Pieces>).

Copyright (c) 2014 clarkerubber

MIT License

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.

## chess.js

Vendored at `app/static/vendor/chess.js` (version 1.4.0).

Copyright (c) 2013, Jeff Hlywa (jhlywa@gmail.com)
All rights reserved.

Redistribution and use in source and binary forms, with or without modification,
are permitted provided that the following conditions are met:

1. Redistributions of source code must retain the above copyright notice, this
   list of conditions and the following disclaimer.
2. Redistributions in binary form must reproduce the above copyright notice,
   this list of conditions and the following disclaimer in the documentation
   and/or other materials provided with the distribution.

THIS SOFTWARE IS PROVIDED BY THE COPYRIGHT HOLDERS AND CONTRIBUTORS "AS IS" AND
ANY EXPRESS OR IMPLIED WARRANTIES, INCLUDING, BUT NOT LIMITED TO, THE IMPLIED
WARRANTIES OF MERCHANTABILITY AND FITNESS FOR A PARTICULAR PURPOSE ARE
DISCLAIMED. IN NO EVENT SHALL THE COPYRIGHT HOLDER OR CONTRIBUTORS BE LIABLE FOR
ANY DIRECT, INDIRECT, INCIDENTAL, SPECIAL, EXEMPLARY, OR CONSEQUENTIAL DAMAGES
(INCLUDING, BUT NOT LIMITED TO, PROCUREMENT OF SUBSTITUTE GOODS OR SERVICES;
LOSS OF USE, DATA, OR PROFITS; OR BUSINESS INTERRUPTION) HOWEVER CAUSED AND ON
ANY THEORY OF LIABILITY, WHETHER IN CONTRACT, STRICT LIABILITY, OR TORT
(INCLUDING NEGLIGENCE OR OTHERWISE) ARISING IN ANY WAY OUT OF THE USE OF THIS
SOFTWARE, EVEN IF ADVISED OF THE POSSIBILITY OF SUCH DAMAGE.

## Python dependencies

FastAPI, Uvicorn, Jinja2, python-chess, and the build-only packages retain their
own licenses as distributed on PyPI. They are installed into a local virtual
environment and are not vendored in this repository.
