#!/usr/bin/env python3
# aiZee Validation Script (Python) v6.29.0
# Source of truth validator - PowerShell wrapper delegates to this script.

import argparse
import ast
import hashlib
import math
import os
import re
import sys
import typing

AI_TITLE_TAGS = ("FILE", "TECH", "WORKFLOW", "SKILL")

class Colors:
    CYAN = '\033[96m'
    GREEN = '\033[92m'
    YELLOW = '\033[93m'
    RED = '\033[91m'
    GRAY = '\033[90m'
    RESET = '\033[0m'

class ValidationContext:
    def __init__(self, fix: bool, interactive: bool, dry_run: bool, force: bool) -> None:
        self.fix = fix
        self.interactive = interactive
        self.dry_run = dry_run
        self.force = force
        self.scanned_count = 0
        self.skipped_count = 0
        self.error_count = 0
        self.warning_count = 0
        self.healed_count = 0
        self.global_headers: dict[str, list[str]] = {}
        self.defined_codes: set[str] = set()

def cprint(text: str, color: str = Colors.RESET) -> None:
    if sys.stdout.isatty():
        print(f"{color}{text}{Colors.RESET}")
    else:
        print(text)

def calculate_entropy(data: str) -> float:
    if not data:
        return 0.0
    freq: dict[str, int] = {}
    for ch in data:
        freq[ch] = freq.get(ch, 0) + 1
    total = len(data)
    return -sum((c / total) * math.log(c / total, 2) for c in freq.values())

def get_fuzzy_match(target: str, file_list: list[str]) -> str | None:
    norm = os.path.normpath(target).lower()
    for f in file_list:
        if os.path.normpath(f).lower() == norm:
            return f
    base = os.path.basename(norm)
    for f in file_list:
        if os.path.basename(f).lower() == base:
            return f
    for f in file_list:
        if base in os.path.basename(f).lower():
            return f
    return None

def collect_rule_files(global_path: str) -> list[str]:
    ignore_lines: list[str] = []
    ignore_file = os.path.join(global_path, ".aiignore")
    if os.path.exists(ignore_file):
        with open(ignore_file, encoding='utf-8', errors='ignore') as f:
            for line in f:
                s = line.strip()
                if s and not s.startswith('#'):
                    ignore_lines.append(s.replace('/', os.sep))

    rule_files: list[str] = []
    for fname in os.listdir(global_path):
        if fname.endswith('.md') and os.path.isfile(os.path.join(global_path, fname)):
            rule_files.append(fname)

    for d in ('rules', 'tech-stack', 'workflows', 'skills', 'characters', 'routines'):
        dir_path = os.path.join(global_path, d)
        if os.path.exists(dir_path):
            for root, _, files in os.walk(dir_path):
                for fname in files:
                    if fname.endswith('.md'):
                        rule_files.append(os.path.relpath(os.path.join(root, fname), global_path))

    filtered: list[str] = []
    for rf in rule_files:
        if not any(pat in rf for pat in ignore_lines):
            filtered.append(rf)
    return filtered

def load_manifest(manifest_path: str) -> dict[str, str]:
    manifest: dict[str, str] = {}
    if os.path.exists(manifest_path):
        with open(manifest_path, encoding='utf-8') as f:
            for line in f:
                m = re.match(r"^\s*([A-Fa-f0-9]{64})\s+(.+)$", line)
                if m:
                    manifest[m.group(2).strip()] = m.group(1).lower()
    return manifest

def check_core_rules(global_path: str, manifest: dict[str, str]) -> bool:
    core_files = ["global-workflow.md", "global-roles.md"]
    rules_dir = os.path.join(global_path, "rules")
    if os.path.exists(rules_dir):
        for f in os.listdir(rules_dir):
            if f.endswith(".md"):
                core_files.append(os.path.join("rules", f))
    for cf in core_files:
        cf_path = os.path.join(global_path, cf)
        if os.path.exists(cf_path):
            with open(cf_path, 'rb') as file_obj:
                h = hashlib.sha256(file_obj.read()).hexdigest()
            if manifest.get(cf) != h:
                cprint(f"Core rule change in {cf} - forcing full scan.", Colors.YELLOW)
                return True
    return False

def extract_headers(content: str) -> list[str]:
    return [m.group(1).strip() for m in re.finditer(r"(?m)^##\s+(\d+(?:\.\d+)?)\.?\s+", content)]

def decode_content(raw: bytes) -> str:
    try:
        return raw.decode('utf-8')
    except UnicodeDecodeError:
        return raw.decode('latin-1')

def _body_after_frontmatter(content: str) -> str:
    """Return file body, stripping YAML frontmatter (--- ... ---) if present."""
    stripped = content.lstrip()
    if not stripped.startswith('---'):
        return stripped
    end = stripped.find('\n---', 3)
    return stripped[end + 4:].lstrip() if end != -1 else stripped

def is_ai_file(content: str) -> bool:
    """True if the file (or its body after YAML frontmatter) starts with an AI tag."""
    body = _body_after_frontmatter(content)
    first_line = body.split('\n')[0].strip()
    return any(first_line.startswith(f"[{tag}]") for tag in AI_TITLE_TAGS)

def _has_yaml_frontmatter_name(content: str) -> bool:
    stripped = content.lstrip()
    if not stripped.startswith('---'):
        return False
    end = stripped.find('\n---', 3)
    if end == -1:
        return False
    front = stripped[:end]
    return bool(re.search(r"(?m)^(?:name|title)\s*:", front))

def check_title(content: str, rel_name: str, ctx: ValidationContext) -> bool:
    """Accept [FILE]/[TECH]/[WORKFLOW]/[SKILL] (AI files), YAML frontmatter with name:
    (package skills), or # H1 / <h1> (human docs)."""
    if is_ai_file(content):
        return False
    if _has_yaml_frontmatter_name(content):
        return False
    if re.search(r"(?m)^#\s+.+", content) or re.search(r"(?i)<h1>.+</h1>", content):
        return False
    cprint(f"ERROR: Missing title in {rel_name} (no AI tag, YAML name:, or # H1)", Colors.RED)
    ctx.error_count += 1
    return True

def check_struct(content: str, rel_name: str, ctx: ValidationContext) -> bool:
    """AI files with [SKILL]/[FILE]/[TECH]/[WORKFLOW] in body MUST have [OBJ] and [RULES].

    Tech-stack files may use [DATA]/[API] sections instead of [RULES] (they
    describe data sources and API endpoints, not behavioral rules).
    """
    if not is_ai_file(content):
        return False
    error = False
    if "[OBJ]" not in content:
        cprint(f"ERROR: Missing [OBJ] in AI file {rel_name}", Colors.RED)
        ctx.error_count += 1
        error = True
    # Tech-stack files use [DATA]/[API] instead of [RULES].
    is_tech_stack = rel_name.startswith("tech-stack") or "[TECH]" in content
    has_rules = "[RULES]" in content
    has_data_or_api = "[DATA]" in content or "[API]" in content
    if not has_rules and not (is_tech_stack and has_data_or_api):
        cprint(f"ERROR: Missing [RULES] in AI file {rel_name}", Colors.RED)
        ctx.error_count += 1
        error = True
    return error

def check_line_endings(content: str, rel_name: str, ctx: ValidationContext) -> tuple[str, bool]:
    if "\r\n" not in content:
        return content, False
    if ctx.fix:
        ctx.healed_count += 1
        cprint(f"Fixed CRLF in {rel_name}", Colors.GRAY)
        return content.replace("\r\n", "\n"), True
    cprint(f"WARNING: CRLF in {rel_name}.", Colors.YELLOW)
    ctx.warning_count += 1
    return content, False

def check_utf8_bom(content: str, file_path: str, rel_name: str, ctx: ValidationContext) -> tuple[str, bool]:
    with open(file_path, 'rb') as f:
        hdr = f.read(3)
    if hdr != b'\xef\xbb\xbf':
        return content, False
    if ctx.fix:
        if content.startswith('\ufeff'):
            content = content[1:]
        ctx.healed_count += 1
        cprint(f"Stripped BOM in {rel_name}", Colors.GRAY)
        return content, True
    cprint(f"WARNING: UTF-8 BOM in {rel_name}.", Colors.YELLOW)
    ctx.warning_count += 1
    return content, False

def check_secrets(content: str, rel_name: str, ctx: ValidationContext) -> bool:
    pat = re.compile(
        r'(?i)(password|api_key|secret|token|private_key|ssh-rsa|BEGIN\s+RSA\s+PRIVATE)'
        r'\s*[:=]\s*[\'"]?([a-zA-Z0-9\/\+\-_=]{20,})[\'"]?'
    )
    mocks = ('placeholder', 'your_', 'secret_here', 'token_here', 'example', 'mysecret', 'dummy', 'xxxx')
    error = False
    for m in pat.finditer(content):
        val = m.group(2)
        if any(mk in val.lower() for mk in mocks):
            continue
        if calculate_entropy(val) > 3.0:
            cprint(f"ERROR: Potential SECRET in {rel_name}: {m.group(0)}", Colors.RED)
            error = True
            ctx.error_count += 1
    return error

def check_mojibake(content: str, rel_name: str, ctx: ValidationContext) -> bool:
    if re.search(r"(\xC3\xA2\x80\x9C|\xC3\xA2\x80\x9D|\xE2\x80\x9C|\xE2\x80\x9D|\uFFFD)", content):
        cprint(f"ERROR: Mojibake in {rel_name}.", Colors.RED)
        ctx.error_count += 1
        return True
    return False

def check_symbolic_codes(content: str, rel_name: str, ctx: ValidationContext) -> bool:
    if "vocabulary.md" in rel_name:
        return False
    error = False
    for m in re.finditer(r"\[([A-Z]{3,4}-\d{2})\]", content):
        code = m.group(1)
        if code not in ctx.defined_codes:
            cprint(f"ERROR: Undefined code [{code}] in {rel_name} (not in rules/vocabulary.md)", Colors.RED)
            error = True
            ctx.error_count += 1
    return error

def handle_broken_section(content: str, raw_t: str, resolved: str, sec: str,
                           rel_name: str, ctx: ValidationContext) -> tuple[str, bool, bool]:
    near = next((h for h in ctx.global_headers[resolved] if h.startswith(sec) or sec.startswith(h)), None)
    if ctx.fix and near and (not ctx.interactive or input(f"Fix -{sec}->-{near} in {rel_name}? [Y/N]: ").strip().upper() == 'Y'):
        content = content.replace(f"{raw_t} -{sec}", f"{raw_t} -{near}")
        ctx.healed_count += 1
        cprint(f"Healed -{sec}->-{near} in {rel_name}", Colors.GRAY)
        return content, False, True
    cprint(f"ERROR: Broken ref -{sec} in {rel_name} (target: {resolved})", Colors.RED)
    ctx.error_count += 1
    return content, True, False

def check_cross_references(content: str, rel_name: str, ctx: ValidationContext) -> tuple[str, bool, bool]:
    error, modified = False, False
    for ref in re.finditer(r"([\w\-\./]+\.md)\s+[-S]\s*(\d+(?:\.\d+)?)", content):
        raw_t, sec = ref.group(1), ref.group(2)
        target = raw_t.replace("/", os.sep)
        resolved = get_fuzzy_match(target, list(ctx.global_headers.keys()))
        if not resolved:
            cprint(f"ERROR: Broken ref in {rel_name}: '{target}' not found", Colors.RED)
            error = True
            ctx.error_count += 1
        elif sec not in ctx.global_headers[resolved]:
            content, err, mod = handle_broken_section(content, raw_t, resolved, sec, rel_name, ctx)
            error = error or err
            modified = modified or mod
        elif (
            ctx.fix
            and target != resolved
            and (not ctx.interactive or input(f"Fix path '{target}'->'{resolved}' in {rel_name}? [Y/N]: ").strip().upper() == 'Y')
        ):
            content = content.replace(raw_t, resolved.replace(os.sep, "/"))
            modified = True
            ctx.healed_count += 1
    return content, error, modified

IGNORED_FILE_REFS = {
    'monthely-maintenance-prompt.md',
    '09-ai-review.md', 'mobile-standards.md', 'gemini.md', 'workflows\\nn-name.md',
    'tech-stack\\xxx.md', 'verification-patterns.md', 'filename.md', 'bug_report.md',
    'feature_request.md', 'tech_stack_request.md', 'pull_request_template.md',
    'active-context.md', 'skill.md', 'memory-archive.md', 'intake.md',
    'rounded.md', 'spacing.md',
    # project-specific placeholder files (referenced conceptually, not tracked)
    'spec.md', 'plan.md', 'implementation_plan.md', 'tasks.md', 'pxx-name.md',
    'research.md', 'data-model.md', 'quickstart.md',
    'audit_report.md', 'capabilities.md', 'world_class_gap.md',
    # external/generated files (agent config, graphify output, ponytail ledger)
    'claude.md', 'agents.md', 'graph_report.md', 'ponytail-debt.md',
    # GitHub-specific adapters not copied by install.ps1
    'copilot-instructions.md',
    # dead/renamed historical references in CHANGELOG
    '09-memory-sync.md',
    # external temp study reports (live outside the aizee root)
    'seo_report.md', 'seo_integration_report.md', 'repos_analysis_report.md',
    # deleted superseded skill
    'seo-content-generator.md',
    # Laravel Boost context files (live in client project's .ai/ dir, not aiZee)
    'laravel.md', 'filament.md', 'project.md',
    # vercel-labs repo named literally "lat.md" (upstream repo ref, not a file)
    'lat.md',
    # MrLesk repo named literally "Backlog.md" (upstream repo ref, not a file)
    'backlog.md',
    # Windsurf global rules live in the user home dir (~/.codeium/...), not the repo
    'global_rules.md',
    # project-voice GENERATED artifacts (produced into the client project's
    # .ai/ dir by the skill at runtime — not tracked aiZee inputs)
    'about-me.md', 'voice.md', 'newsletter-voice.md',
    # rules_materializer OUTPUT targets (descriptive refs to what the tool emits,
    # not tracked input files): Aider reads CONVENTIONS.md, Devin reads .devin/rules/aizee.md
    'conventions.md', 'aizee.md',
    # external temp study reports (live outside the aizee root)
    'mobile_strengthening_report.md',
    # files in external repos referenced descriptively (e.g. RNCopilot's docs/AI-GUIDE.md)
    'ai-guide.md',
    # example skill directory structure in workflow 30 template (glossary/cheatsheet
    # are illustrative of what a skill *may* contain, not tracked aiZee files)
    'glossary.md', 'cheatsheet.md',
    # illustrative cross-reference example in workflow 59 (react-19.md is used
    # as a hypothetical pairing with nextjs-16.md, not an actual tracked file)
    'react-19.md',
    # working-root-only artifacts referenced from Memory.md audit entries —
    # temp/ and nested .ai/ dirs are not synced to the deployment mirror
    'temp\\competitor-study-v3\\analysis.md', '.ai\\repos-report.md', 'repos-report.md',
    # session review reports under the gitignored .ai/ working dir
    'ccgs-report.md', 'star-repos-report.md', 'star-repos-report-batch2.md',
    'ui-repos-report.md', 'repos-study.md', 'review-findings.md',
    'repo-study-2026-11.md', 'vercel-labs-study-2026-11.md',
    'ideas-repo-study-2026-11.md', 'repo-study-2026-11-10.md',
    # pre-2026-11-14 names — files moved+renamed under docs/ subtrees
    # (prompts/, studies/, archive/); historical refs stay readable
    'deep_audit_prompt.md', 'deep_research_prompt.md',
    'maintenance_prompt.md', 'review-prompt.md',
    'repo-study-2026-11-12.md', 'production-readiness-2026-11.md',
    'features.md',
    # dated report placeholder name used inside the deep-research prompt doc
    'repo-study-YYYY-MM-DD.md',
    # external-repo / generated-artifact names referenced descriptively:
    # impeccable's PRODUCT.md truth file; ui-ux-pro-max's generated MASTER.md output
    'product.md', 'master.md',
    # workflow-65 GENERATED artifacts (goldfish review output names — produced
    # into the spec's artifacts dir at runtime, not tracked aiZee inputs)
    'doc.md', 'goldfish_review_report.md', 'consolidated_review_report.md',
    # bridge-anything skill runtime artifacts — the agent creates these three
    # files in the bridge repository it builds, they are not skill inputs
    'bridge.md', 'unknowns.md', 'data-protection.md',
    # illustrative example sheet name in the characters/ convention docs —
    # <name>-char.md filled in, not a tracked file itself
    'sara-char.md',
    # external kit doc — lives under ~/.aizee/media/kits/motion-graphics/
    # (device-local install outside the repo, not a tracked aiZee file)
    'generative-video.md',
    # archives/ is excluded from the deployment mirror (update_aizee.bat /XD)
    # — working-root-only session index referenced from Memory.md audit entries
    'devin-sessions-index.md',
    # temp/ user-owned router notes — ephemeral working-tree file referenced
    # from Memory.md cleanup notes, never a tracked aiZee input
    'notes-hg8145v5-router.md',
    # gitignored working-root research/prompt artifacts referenced from
    # Memory.md and automotive tech-stack provenance notes. They are real on
    # the maintainer machine but intentionally absent from clean clones.
    'docs/prompts/deep-research-prompt.md',
    'docs/prompts/comprehensive-review-prompt.md',
    'refs/routines/comprehensive-review.md',
    'temp/auto-research-2026-11-25/candidate-ledger.md',
    'temp/auto-research-2026-11-25/claims-ledger.md',
    # AUTO persona research dossier — local evidence ledger, gitignored refs/
    'refs/automotive-embedded-research-2026-11-27.md',
}
IGNORED_FILE_REFS.update({

    # adopted agent-skills runtime/external refs - artifacts produced in
    # user projects at runtime (.claude/.agents product-marketing, .memlog,
    # BMAD ticket-tree docs) or external tool-registry pages the skills cite;
    # not tracked aiZee inputs (same convention as project-voice/goldfish above)
    '-customer-notice.md',
    '-log.md',
    '-primary.md',
    '.memlog.md',
    '01.md',
    '02.md',
    '03.md',
    '0X.md',
    'BOND.md',
    'CREED.md',
    'EXPERIENCE.md',
    'HOW-I-REMEMBER.md',
    'PERSONA.md',
    'PULSE.md',
    'REGISTRY.md',
    'VARIANT.md',
    'YYYY-MM-DD-first-breath.md',
    'YYYY-MM-DD.md',
    'YYYY-MM.md',
    '_summary.md',
    'activecampaign.md',
    'ahrefs.md',
    'airtable.md',
    'amplitude.md',
    'apify.md',
    'apollo.md',
    'attentive.md',
    'attio.md',
    'audiencetap.md',
    'brevo.md',
    'browserbase.md',
    'bug-checkout-total-ignores-discount-codes.md',
    'calendly.md',
    'candidate.archify.md',
    'capterra.md',
    'claims.md',
    'clay.md',
    'close.md',
    'converly.md',
    'conversion-tracking.md',
    'crossbeam.md',
    'customer-io.md',
    'dataforseo.md',
    'db-rules.md',
    'deferred-work.md',
    'dub-co.md',
    'epic-cart-rules.md',
    'exa.md',
    'experience.md',
    'final_plan.md',
    'firecrawl.md',
    'first-breath.md',
    'fullenrich.md',
    'g2.md',
    'ga4.md',
    'github.md',
    'google-search-console.md',
    'heygen.md',
    'heyreach.md',
    'homepage.md',
    'hubspot.md',
    'hyperframes.md',
    'icp.md',
    'identifier-lookup.md',
    'initiative-checkout.md',
    'instantly.md',
    'introw.md',
    'inventory.md',
    'keyword-shortlist.md',
    'kit.md',
    'klaviyo.md',
    'leadmagic.md',
    'lemlist.md',
    'linkedin-ads.md',
    'listening-sources.md',
    'location-pages-and-measurement.md',
    'mailchimp.md',
    'marketing-os.md',
    'media-list.md',
    'meditation-vs-regulation.md',
    'mention-me.md',
    'meta-ads.md',
    'mixpanel.md',
    'module-setup.md',
    'monday.md',
    'nitrosend.md',
    'notes.md',
    'notion.md',
    'onboarding-recommendation.md',
    'partnerstack.md',
    'pending.md',
    'plausible.md',
    'plivo.md',
    'ploy.md',
    'posthog.md',
    'postscript.md',
    'prd-billing.md',
    'prd-checkout.md',
    'prd-drift.md',
    'prd-quill.md',
    'prd-x.md',
    'pricing.md',
    'product-marketing-context.md',
    'product-marketing.md',
    'progress.md',
    'prompts.md',
    'queue.md',
    'rankparse.md',
    'rb2b.md',
    'replacement.md',
    'resend.md',
    'review-rubric.md',
    'rewardful.md',
    'salesforce.md',
    'savvycal.md',
    'scrapecreators.md',
    'segment.md',
    'semrush.md',
    'sendgrid.md',
    'session-01.md',
    'session-02.md',
    'similarweb.md',
    'snov.md',
    'sound-philosophy.md',
    'sparktoro.md',
    'spike-discount-engine-latency.md',
    'story-apply-discount-codes-plan.md',
    'story-cart-service-scaffold-plan.md',
    'story-cart-service-scaffold.md',
    'stripe.md',
    'supermetrics.md',
    'target.md',
    'theirstack.md',
    'tiktok-ads.md',
    'tolt.md',
    'truelist.md',
    'twilio.md',
    'validation-report.md',
    'zapier.md',
    'zoominfo.md',
    # path-qualified README refs (basename readme.md stays resolvable)
    'snippets/README.md',
    # directing-stickman-videos (vendored skill): upstream root README
    # editions cited by name in getting-started.md, plus project-local
    # artifacts the skill tells the agent to CREATE (never tracked inputs).
    'music-credits.md',
    'publishing/metadata.md',
    'readme.en.md',
    'readme.fr.md',
    'readme.id.md',
    'readme.ja.md',
    'readme.ko.md',
    'readme.pt-br.md',
    'readme.tr.md',
    'readme.zh-cn.md',
    # blood ecosystem mirrors (anomalyco org): refs into the upstream repos
    # or the installed Blood toolchain tree — the mirrored skills copy the
    # upstream prose verbatim, and those files never live inside aiZee.
    'docs/windows-bootstrap.md',
    'docs/compiler-workflow.md',
    'docs/invariants.md',
    'docs/blood-defaults.md',
    'pkg/readme.md',
    '../../pkg/readme.md',
    'pkg/tui/readme.md',
    'pkg/ui/readme.md',
    'releasing.md',
    'upgrade.md',
    'third-party-notices.md',
    'plugins/readme.md',
})

_IGNORED_FILE_REFS_NORM = {x.replace("\\", "/").lower() for x in IGNORED_FILE_REFS}

def check_file_references(content: str, rel_name: str, ctx: ValidationContext, global_path: str) -> bool:
    error = False
    for ref in re.finditer(r"(?<![\w/])(\.?[\w\-./]+\.md)\b", content):
        raw_t = ref.group(1)
        if re.match(r"^\s+[-S]\s*\d+", content[ref.end():]):
            continue
        # Skip wildcard/template references like .gsap/pages/*.animation.md or .gsap/pages/<page>.animation.md
        # Use a tight window so version ranges like <0.9.17 in the previous line do not hide real refs.
        prefix = content[max(0, ref.start()-12):ref.start()]
        if '*' in prefix or '<' in prefix or '>' in prefix:
            continue
        # Skip URL-based .md references (https://, http://, //)
        # The regex captures `//host/path.md` from URLs like `https://...md`
        if raw_t.startswith("//"):
            continue
        target = raw_t.replace("/", os.sep)
        # Root-relative resolution: a ref must never hardcode the install
        # dir name (.ai on the dev mirror, aizee on deployments, anything
        # else on user installs). Relativize absolute refs that point under
        # the discovered root, and strip a leading root-name or ./ segment.
        root_name = os.path.basename(os.path.normpath(global_path))
        sep_root = os.sep + root_name + os.sep
        if sep_root in target:
            target = target.split(sep_root)[-1]
        elif target.startswith(root_name + os.sep):
            target = target[len(root_name) + 1:]
        elif target.startswith("." + os.sep):
            target = target[2:]
        base = os.path.basename(target).lower()
        # Normalize separators so IGNORED_FILE_REFS entries match on any OS
        norm = target.replace("\\", "/").lower()
        if norm in _IGNORED_FILE_REFS_NORM or base in _IGNORED_FILE_REFS_NORM:
            continue
        if get_fuzzy_match(target, list(ctx.global_headers.keys())):
            continue
        if os.path.exists(os.path.join(global_path, target)):
            continue
        # Skill-internal relative refs (e.g. ../renderers/x/README.md cited
        # inside skills/<name>/references/) resolve against the citing file's dir.
        local = os.path.normpath(os.path.join(global_path, os.path.dirname(rel_name), target))
        if os.path.exists(local):
            continue
        cprint(f"ERROR: Broken file ref in {rel_name}: '{raw_t}' not found", Colors.RED)
        error = True
        ctx.error_count += 1
    return error

def check_trailing_newlines(content: str, rel_name: str, ctx: ValidationContext) -> tuple[str, bool]:
    if not content.endswith("\n"):
        if ctx.fix:
            ctx.healed_count += 1
            cprint(f"Added trailing newline to {rel_name}", Colors.GRAY)
            return content + "\n", True
        cprint(f"WARNING: Missing trailing newline in {rel_name}.", Colors.YELLOW)
        ctx.warning_count += 1
    elif content.endswith("\n\n"):
        if ctx.fix:
            ctx.healed_count += 1
            cprint(f"Normalized trailing newlines in {rel_name}", Colors.GRAY)
            return content.rstrip("\n") + "\n", True
        cprint(f"WARNING: Multiple trailing newlines in {rel_name}.", Colors.YELLOW)
        ctx.warning_count += 1
    return content, False

def extract_version(path: str, regex: str) -> str:
    if not os.path.exists(path):
        return "NF"
    with open(path, encoding='utf-8', errors='ignore') as f:
        m = re.search(regex, f.read())
    return m.group(1) if m else "NF"

def check_version_consistency(global_path: str, ctx: ValidationContext) -> bool:
    vp = r'(\d+\.\d+\.\d+)'
    versions = {
        "README.md":           extract_version(os.path.join(global_path, "README.md"),                 r"badge/.*?-" + vp),
        "README-AR.md":        extract_version(os.path.join(global_path, "README-AR.md"),              r"badge/.*?-" + vp),
        "CHANGELOG.md":         extract_version(os.path.join(global_path, "CHANGELOG.md"),             r"(?m)^##\s*\[v?" + vp + r"\]"),
        "validate-globals.ps1":extract_version(os.path.join(global_path, "scripts", "validate-globals.ps1"), r"Validation.*?v" + vp),
        "validate-globals.py": extract_version(os.path.join(global_path, "scripts", "validate-globals.py"),  r"Validation.*?v" + vp),
        "manifest.json":       extract_version(os.path.join(global_path, "manifest.json"),               r'"version"\s*:\s*"' + vp + r'"\s*\}'),
        "manifest.json(_meta)":extract_version(os.path.join(global_path, "manifest.json"),               r'"_meta"[^}]*"version"\s*:\s*"' + vp),
    }
    unique = {v for v in versions.values() if v != "NF"}
    if len(unique) != 1:
        details = ", ".join(f"{k}={v}" for k, v in versions.items())
        cprint(f"ERROR: Version mismatch: {details}", Colors.RED)
        ctx.error_count += 1
        return False
    cprint(f"Version: {next(iter(unique))} (all consistent)", Colors.GREEN)
    return True

_VENDORED_SKILL_CACHE: dict[str, bool] = {}

def is_vendored_skill_file(rel_name: str, global_path: str) -> bool:
    """Vendored third-party skills (``vendored_from:`` in SKILL.md frontmatter)
    are exempt from aiZee internal authoring gates — same convention as the
    security sweep, which treats vendored assets as third-party content.
    Secrets/encoding hygiene checks still apply; integrity is enforced by
    ``aizee skill lock-check`` and ``aizee skill validate`` instead."""
    parts = rel_name.replace("\\", "/").split("/")
    if len(parts) < 3 or parts[0] != "skills":
        return False
    skill_dir = parts[1]
    cached = _VENDORED_SKILL_CACHE.get(skill_dir)
    if cached is not None:
        return cached
    vendored = False
    skill_md = os.path.join(global_path, "skills", skill_dir, "SKILL.md")
    if os.path.exists(skill_md):
        try:
            with open(skill_md, encoding="utf-8", errors="ignore") as fh:
                head = fh.read(2000)
            vendored = head.startswith("---") and "vendored_from:" in head
        except OSError:
            vendored = False
    _VENDORED_SKILL_CACHE[skill_dir] = vendored
    return vendored

def validate_single_file(rel_name: str, data: dict[str, typing.Any], ctx: ValidationContext, global_path: str) -> tuple[str | None, bool]:
    content = data['content']
    ctx.scanned_count += 1

    vendored          = is_vendored_skill_file(rel_name, global_path)
    content, le_mod   = check_line_endings(content, rel_name, ctx)
    content, bom_mod  = check_utf8_bom(content, data['full_path'], rel_name, ctx)
    sec_err            = check_secrets(content, rel_name, ctx)
    if vendored:
        title_err = struct_err = ref_err = fref_err = moji_err = code_err = False
        ref_mod = False
    else:
        title_err          = check_title(content, rel_name, ctx)
        struct_err         = check_struct(content, rel_name, ctx)
        content, ref_err, ref_mod = check_cross_references(content, rel_name, ctx)
        fref_err           = check_file_references(content, rel_name, ctx, global_path)
        moji_err           = check_mojibake(content, rel_name, ctx)
        code_err           = check_symbolic_codes(content, rel_name, ctx)
    content, nl_mod    = check_trailing_newlines(content, rel_name, ctx)

    error_found   = sec_err or title_err or struct_err or ref_err or fref_err or moji_err or code_err
    file_modified = le_mod or bom_mod or ref_mod or nl_mod

    if file_modified and not ctx.dry_run:
        with open(data['full_path'], 'w', encoding='utf-8', newline='\n') as f:
            f.write(content)
        with open(data['full_path'], 'rb') as f:
            data['hash'] = hashlib.sha256(f.read()).hexdigest()

    return (data['hash'] if not error_found else None), error_found

def run_pass1(rule_files: list[str], global_path: str, manifest: dict[str, str],
              force: bool, ctx: ValidationContext) -> dict[str, dict[str, typing.Any]]:
    file_data: dict[str, dict[str, typing.Any]] = {}
    for rel in rule_files:
        fpath = os.path.join(global_path, rel)
        with open(fpath, 'rb') as f:
            raw = f.read()
        current_hash = hashlib.sha256(raw).hexdigest()
        content = decode_content(raw)
        ctx.global_headers[rel] = extract_headers(content)
        if not force and rel in manifest and manifest[rel] == current_hash:
            ctx.skipped_count += 1
            continue
        file_data[rel] = {'content': content, 'full_path': fpath, 'hash': current_hash}
    return file_data

def parse_args() -> argparse.Namespace:
    p = argparse.ArgumentParser(description="aiZee Validation v6.29.0")
    p.add_argument("--dry-run",            action="store_true", help="Scan without writing")
    p.add_argument("--generate-manifest",  action="store_true", help="Force regenerate manifest")
    p.add_argument("--force",              action="store_true", help="Bypass manifest cache")
    p.add_argument("--fix",                action="store_true", help="Self-healing auto-correct")
    p.add_argument("--interactive",        action="store_true", help="Prompt before each fix")
    return p.parse_args()

def check_runtime_exports(global_path: str, ctx: ValidationContext) -> None:
    """Fail when runtime/__init__.py ``__all__`` advertises unresolvable exports.

    Each export must resolve through a ``_LAZY_TABLE`` entry (whose submodule
    file must exist) or a ``runtime/<name>.py`` submodule - the same two paths
    ``__getattr__`` uses. Deleted modules must drop their exports; otherwise
    ``from runtime import X`` raises ImportError at use time. This is the check
    that would have caught the skill_routing-purge residue (70 dangling names).
    """
    init_path = os.path.join(global_path, "runtime", "__init__.py")
    if not os.path.exists(init_path):
        return
    try:
        with open(init_path, encoding="utf-8") as fh:
            tree = ast.parse(fh.read())
    except (OSError, SyntaxError) as exc:
        cprint(f"ERROR: cannot parse runtime/__init__.py: {exc}", Colors.RED)
        ctx.error_count += 1
        return

    all_names: list[str] = []
    lazy_names: set[str] = set()
    lazy_mods: set[str] = set()
    for node in ast.walk(tree):
        targets = node.targets if isinstance(node, ast.Assign) else (
            [node.target] if isinstance(node, ast.AnnAssign) else [])
        value = getattr(node, "value", None)
        for target in targets:
            if not (isinstance(target, ast.Name) and isinstance(value, (ast.List, ast.Tuple))):
                continue
            if target.id == "__all__":
                all_names = [
                    e.value for e in value.elts
                    if isinstance(e, ast.Constant) and isinstance(e.value, str)
                ]
            elif target.id == "_LAZY_TABLE":
                for elt in value.elts:
                    if isinstance(elt, ast.Tuple) and len(elt.elts) >= 2:
                        if isinstance(elt.elts[0], ast.Constant) and isinstance(elt.elts[0].value, str):
                            lazy_names.add(elt.elts[0].value)
                        if isinstance(elt.elts[1], ast.Constant):
                            lazy_mods.add(str(elt.elts[1].value))

    runtime_dir = os.path.join(global_path, "runtime")
    for mod in sorted(lazy_mods):
        base = os.path.join(global_path, mod.replace(".", os.sep))
        if not os.path.exists(base + ".py") and not os.path.exists(
            os.path.join(base, "__init__.py")
        ):
            cprint(f"ERROR: _LAZY_TABLE points to missing module {mod}", Colors.RED)
            ctx.error_count += 1
    for name in all_names:
        if name in lazy_names:
            continue
        if os.path.exists(os.path.join(runtime_dir, f"{name}.py")):
            continue
        if os.path.isdir(os.path.join(runtime_dir, name)):
            continue
        cprint(f"ERROR: runtime __all__ export '{name}' is unresolvable "
               "(no _LAZY_TABLE entry, no submodule)", Colors.RED)
        ctx.error_count += 1


def check_workflow_counts(global_path: str, ctx: ValidationContext) -> None:
    """Warn if workflow/README.md numbered-workflow count matches the filesystem.

    Counts only numbered workflows (``NN-*.md``) to stay consistent with
    ``scripts/sync_docs.py`` and the README's "Numbered Workflows" section.
    Standards/reference files (e.g. ``git-standards.md``) carry the
    ``[WORKFLOW]`` tag but are not numbered trigger-based protocols.
    """
    wf_dir = os.path.join(global_path, "workflows")
    if not os.path.isdir(wf_dir):
        return
    numbered_re = re.compile(r"^\d{2}-.+\.md$")
    workflow_files = [f for f in os.listdir(wf_dir) if numbered_re.match(f)]
    readme_path = os.path.join(wf_dir, "README.md")
    if os.path.exists(readme_path):
        with open(readme_path, encoding="utf-8", errors="ignore") as fh:
            readme_text = fh.read()
        # report as warning, not error, since prose is hand-maintained
        if str(len(workflow_files)) not in readme_text:
            cprint(f"WARNING: workflows/README.md count may not match {len(workflow_files)} numbered workflow files", Colors.YELLOW)
            ctx.warning_count += 1


def main() -> None:
    args = parse_args()
    global_path = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    os.chdir(global_path)

    vocab_path = os.path.join(global_path, "rules", "vocabulary.md")
    if not os.path.exists(vocab_path):
        cprint(f"MISCONFIG: rules/vocabulary.md not found at {vocab_path}", Colors.RED)
        sys.exit(2)

    cprint(f"aiZee Validation v6.29.0 [Fix: {'ON' if args.fix else 'OFF'}]", Colors.CYAN)

    rule_files = collect_rule_files(global_path)
    manifest_path = os.path.join(global_path, "integrity.manifest")
    manifest = load_manifest(manifest_path)
    force = args.force or args.generate_manifest or check_core_rules(global_path, manifest)

    ctx = ValidationContext(args.fix, args.interactive, args.dry_run, args.force)

    with open(vocab_path, encoding='utf-8', errors='ignore') as f:
        for m in re.finditer(r"\[([A-Z]{3,4}-\d{2})\]", f.read()):
            ctx.defined_codes.add(m.group(1))

    file_data = run_pass1(rule_files, global_path, manifest, force, ctx)

    new_manifest = manifest.copy()
    # Remove stale manifest entries for files that no longer exist
    existing_files = set(rule_files)
    for stale in list(new_manifest.keys()):
        if stale not in existing_files:
            del new_manifest[stale]

    for rel in file_data:
        h, err = validate_single_file(rel, file_data[rel], ctx, global_path)
        if not err and h:
            new_manifest[rel] = h
        elif rel in new_manifest:
            del new_manifest[rel]
        if not err:
            cprint(f"  PASS: {rel}", Colors.GREEN)

    check_version_consistency(global_path, ctx)
    check_workflow_counts(global_path, ctx)
    check_runtime_exports(global_path, ctx)

    if not args.dry_run and (ctx.error_count == 0 or args.fix):
        cprint("Updating integrity.manifest...", Colors.CYAN)
        with open(manifest_path, 'w', encoding='utf-8', newline='\n') as f:
            for rel, h in sorted(new_manifest.items()):
                f.write(f"{h}  {rel}\n")

    print(f"\nSummary: Scanned={ctx.scanned_count}, Skipped={ctx.skipped_count}, "
          f"Errors={ctx.error_count}, Warnings={ctx.warning_count}, Healed={ctx.healed_count}")
    if ctx.error_count > 0:
        sys.exit(1)
    sys.exit(0)

if __name__ == "__main__":
    main()

