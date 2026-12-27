import { z } from "zod";

const Model = z.string().regex(/^[\w./:@#-]+$/, "model may contain letters, digits and ./:@#-_");
const seconds = z.number().int().min(5).max(86_400);

export const Step = z.strictObject({
  id: z.string().regex(/^[a-z0-9][a-z0-9-]{0,31}$/),
  role: z.string().min(1).max(60),
  adapter: z.enum(["helium", "opencode", "claude", "codex", "custom"]),
  /** read: any file change made by the step is reverted. */
  access: z.enum(["read", "write"]).default("write"),
  model: Model.optional(),
  systemPrompt: z.string().max(20_000).default(""),
  /** custom adapter only: argv; the prompt arrives on stdin. */
  command: z.array(z.string()).min(1).optional(),
  extraArgs: z.array(z.string()).default([]),
  /** Extra environment variables this step may see. */
  passEnv: z.array(z.string()).default([]),
  timeoutSec: seconds.default(1800),
  idleTimeoutSec: seconds.default(300),
  continueOnError: z.boolean().default(false),
});

export const Pipeline = z
  .strictObject({
    $schema: z.string().optional(),
    version: z.literal(1),
    name: z.string().min(1),
    /** Runs once in the fresh worktree, e.g. ["bun","install"]: ignored files are not copied there. */
    setup: z.array(z.string()).min(1).optional(),
    steps: z.array(Step).min(1).max(5),
  })
  .superRefine((value, ctx) => {
    const ids = new Set<string>();
    value.steps.forEach((step, i) => {
      if (ids.has(step.id)) ctx.addIssue({ code: "custom", path: ["steps", i, "id"], message: "duplicate step id" });
      ids.add(step.id);
      if ((step.adapter === "custom") !== Boolean(step.command))
        ctx.addIssue({ code: "custom", path: ["steps", i, "command"], message: "command is required for custom and only for custom" });
    });
  });

export type Step = z.infer<typeof Step>;
export type Pipeline = z.infer<typeof Pipeline>;
