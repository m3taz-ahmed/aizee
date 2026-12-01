---
name: rails-patterns
always: true
description: Ruby on Rails idioms — convention over configuration, ActiveRecord correctness, migrations, security defaults, and fat-model/thin-controller boundaries. Adopted from affaan-m/ECC's Rails packs. Do not use for non-Rails Ruby — this assumes the framework.
triggers:
  - rails
  - ruby on rails
  - activerecord
  - rails migration
  - rspec rails
---
[SKILL] rails-patterns
[OBJ] Ship Rails that follows the framework instead of fighting it: safe migrations, scoped queries, thin controllers, and defaults kept secure.
[RULES]
1. [REQ] Migrations are contract changes: never `add_column` with a default on a big table without `algorithm: :concurrently`-equivalent safety, never `remove_column`/`rename_column` in the same deploy as code using it (expand/contract), and `change` must be reversible or split into `up`/`down`.
2. [REQ] Query correctness: N+1s fixed with `includes`/`preload`/`eager_load` chosen deliberately, `find_each`/`in_batches` for large sets, `exists?` over `present?`/`any?` on relations, and unscoped user input is never interpolated into `where(...)` — bind params only.
3. [REQ] Mass-assignment: `params.require(...).permit(...)` whitelists on every write; `attr_protected`/`attr_accessible` patterns and `Model.create(params)` without strong params are CRITICAL findings.
4. [REQ] Thin controllers: a controller action is request -> one service/model call -> response. Business logic in controllers, views, or helpers is a finding; fat model or PORO service, not private controller methods.
5. [REQ] Model honesty: validations that match the DB constraints (uniqueness needs a DB index, presence needs `null: false`), `dependent:` declared on every association (`:destroy`/`:nullify`/`:restrict_with_error`), and `counter_cache` or `size` over `count` in hot paths.
6. [REQ] Security defaults kept: `protect_from_forgery` present on web actions, `config.force_ssl` in production, `filter_parameters` covering secrets in logs, `Content-Security-Policy` not disabled, and no `html_safe`/`raw` on user data — ever.
7. [REQ] Background work off the request path: mailers, external APIs, and heavy computation go through ActiveJob/Sidekiq — synchronous external calls inside actions are findings.
8. [REQ] Credentials via `Rails.application.credentials`/env, never in source; `config/environments/*` differences are deliberate (cache_classes, eager_load, log_level).
9. [CMD] Scopes as class methods or `scope` lambdas returning relations — composable, testable, chainable. Raw SQL last, `Arel` or sanitized fragments first.
10. [CMD] REST-shaped routes: `resources` over `get`/match sprawl; non-REST actions get a named member/collection route, not a catch-all.
11. [PROHIBIT] `update_attribute`/`update_column`/`skip_callback` in normal flow (bypass validations), `before_action` skipped on auth filters, and `.try` chains where a null-safe path or guard clause states intent.
12. [PROHIBIT] Environment logic in `development.rb`/`production.rb` duplicating logic that belongs in config or a concern — keep env files declarative.
