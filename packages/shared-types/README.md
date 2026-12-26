# shared-types

TypeScript types for the API's responses (TDD section 4). The web app imports them as
`import type { Article } from "@spandanam/shared-types/articles"`, an alias set in `apps/web/tsconfig.json`.

Types only: always use `import type`, because the web build doesn't bundle code from outside `apps/web`.
Keep each file in step with its Pydantic model in `apps/api/app/schemas/`.
