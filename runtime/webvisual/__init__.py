#!/usr/bin/env python3
"""Web visual verification — viewport matrix + in-page checks.

Ideas ported from 100x ``lib/matrix.mjs`` and ``lib/page-checks.mjs``
(MIT, (c) 2026 Dead Internet Studios), adapted for aiZee. The doctrine: a
page is not seen until it is seen on the screens people use — phone,
small phone, landscape, tablet, desktop — and a screenshot is not proof
until someone checks it is not blank. In-page checks measure what a
screenshot cannot: tap targets, overflow, tiny text, truncation, overlap.
"""

from __future__ import annotations

from runtime.webvisual.runner import SEVERITY_ORDER, MatrixResult, VisualVerifier
from runtime.webvisual.viewports import MATRICES, VIEWPORTS

__all__ = ["MATRICES", "SEVERITY_ORDER", "VIEWPORTS", "MatrixResult", "VisualVerifier"]
