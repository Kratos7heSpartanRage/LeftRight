import { ArrowRight, X } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { Checks } from "./components/Checks";
import { Example } from "./components/Example";
import { Field } from "./components/Field";
import { Logo } from "./components/Logo";
import { Trouble } from "./components/Trouble";
import { Workspace } from "./components/Workspace";
import { calm } from "./hooks/useTween";
import {
  asProblem,
  getCampaign,
  getPlan,
  getReady,
  merge,
  parseBrief,
  streamPlan,
  type Campaign,
  type Patch,
  type Plan,
  type Problem,
  type StageEvent,
} from "./lib/api";
import { count, plural, rupees, sentence, shortRupees, words } from "./lib/format";
import { forget, readRecents, remember } from "./lib/recents";

const EXAMPLES: [string, string][] = [
  ["Sunscreen, ₹10 lakh", "Launching a premium sunscreen for college students in India. Budget ₹10 lakh."],
  ["Earbuds, ₹8 lakh", "Promote budget wireless earbuds to students. We have ₹8 lakh."],
  ["Web series, ₹12 lakh", "A new comedy web series, and we want as many views as possible for ₹12 lakh."],
  ["Protein powder", "Protein powder for people who work out at home"],
];
/** How many dots to draw until the real size of the pool is known. */
const DOTS = 780;

type Stages = Partial<Record<StageEvent["stage"], StageEvent>>;
type View = "home" | "working" | "plan";

const planIdFromUrl = () => location.hash.match(/^#\/plan\/([\w-]+)$/)?.[1];

export default function App() {
  const [view, setView] = useState<View>(planIdFromUrl() ? "working" : "home");
  const [brief, setBrief] = useState("");
  const [campaign, setCampaign] = useState<Campaign | null>(null);
  const [stages, setStages] = useState<Stages>({});
  const [versions, setVersions] = useState<Plan[]>([]);
  const [index, setIndex] = useState(0);
  const [problem, setProblem] = useState<{ p: Problem; retry?: (patch: Patch) => void } | null>(null);
  const [pool, setPool] = useState<{ n: number; simulated: boolean } | null>(null);
  const [arriving, setArriving] = useState(false);
  const run = useRef(0);

  useEffect(() => {
    getReady()
      .then((r) => setPool({ n: +r.creators, simulated: r.intel_adapter === "mock" }))
      .catch(() => {});
  }, []);

  const open = useCallback(async (id: string) => {
    const mine = ++run.current;
    setProblem(null);
    setStages({});
    setView("working");
    try {
      const plan = await getPlan(id);
      const c = await getCampaign(plan.campaign_id);
      if (mine !== run.current) return;
      setCampaign(c);
      setBrief(c.raw_brief);
      setVersions([plan]);
      setArriving(false);
      setIndex(0);
      setView("plan");
    } catch (e) {
      if (mine !== run.current) return;
      setProblem({ p: asProblem(e) });
      setView("home");
      history.replaceState(null, "", " ");
    }
  }, []);

  const home = useCallback(() => {
    run.current++;
    if (location.hash) history.pushState(null, "", location.pathname);
    setView("home");
    setCampaign(null);
    setProblem(null);
    scrollTo(0, 0);
  }, []);

  useEffect(() => {
    const sync = () => {
      const id = planIdFromUrl();
      if (id) void open(id);
      else home();
    };
    if (planIdFromUrl()) sync();
    addEventListener("popstate", sync);
    return () => removeEventListener("popstate", sync);
  }, [open, home]);

  const generate = async (c: Campaign, override?: Patch) => {
    const mine = ++run.current;
    setProblem(null);
    setStages({});
    setView("working");
    try {
      const id = await streamPlan(c.campaign_id, override, (e) => {
        if (mine === run.current) setStages((s) => ({ ...s, [e.stage]: e }));
      });
      const [plan] = await Promise.all([
        getPlan(id),
        // Let the chosen dots finish growing; the plan is loading meanwhile.
        new Promise((r) => setTimeout(r, calm() ? 0 : 1100)),
      ]);
      if (mine !== run.current) return;
      remember(plan, c.raw_brief);
      history.pushState(null, "", `#/plan/${plan.plan_id}`);
      scrollTo(0, 0);
      setVersions([plan]);
      setArriving(true);
      setIndex(0);
      setView("plan");
    } catch (e) {
      if (mine !== run.current) return;
      setProblem({ p: asProblem(e), retry: (patch) => void generate(c, merge(override ?? {}, patch)) });
      setView("home");
    }
  };

  const submit = async (text: string, answers?: { budget_inr?: number; product_category?: string }) => {
    const mine = ++run.current;
    setProblem(null);
    try {
      const c = await parseBrief(text, answers as Parameters<typeof parseBrief>[1]);
      if (mine !== run.current) return;
      setCampaign(c);
      if (c.status === "ready_to_optimize") await generate(c);
    } catch (e) {
      if (mine === run.current) setProblem({ p: asProblem(e) });
    }
  };

  const addVersion = (plan: Plan) => {
    setVersions((v) => [...v.slice(0, index + 1), plan]);
    setIndex(index + 1);
    remember(plan, campaign!.raw_brief);
    history.replaceState(null, "", `#/plan/${plan.plan_id}`);
  };
  const goTo = (i: number) => {
    setIndex(i);
    history.replaceState(null, "", `#/plan/${versions[i].plan_id}`);
  };

  if (view === "plan" && campaign && versions[index])
    return (
      <Workspace
        campaign={campaign}
        versions={versions}
        index={index}
        arriving={arriving}
        pool={pool?.n}
        onVersion={goTo}
        onNew={addVersion}
        onBack={home}
        onHome={() => (setBrief(""), home())}
      />
    );
  const working = view === "working";
  return (
    <>
      <div className="field stage">
        {/* One canvas for both screens, so the ₹ itself becomes the creators being checked. */}
        <Field
          mode={working ? "working" : "home"}
          total={pool?.n || DOTS}
          eligible={stages.guardrails?.eligible}
          chosen={stages.optimizer?.creators}
        />
        {working ? (
          <Working brief={brief} stages={stages} onCancel={home} />
        ) : (
          <Home
            brief={brief}
            setBrief={(b) => (setBrief(b), setCampaign(null), setProblem(null))}
            campaign={campaign}
            problem={problem}
            pool={pool}
            onSubmit={submit}
            onOpen={(id) => (history.pushState(null, "", `#/plan/${id}`), void open(id))}
          />
        )}
      </div>
      {!working && (
        <>
          <Example />
          <Checks />
          <footer className="band about closing">
            <div>
              <h2>What this can't tell you</h2>
              <ul>
                <li>What a creator will actually charge. Prices here are simulated.</li>
                <li>How many people will buy. It forecasts views and engagement, not sales.</li>
                <li>An exact number. View counts swing a lot, so you always see the range.</li>
              </ul>
            </div>
            <button
              className="main"
              onClick={() => {
                scrollTo({ top: 0, behavior: calm() ? "auto" : "smooth" });
                document.getElementById("brief")?.focus({ preventScroll: true });
              }}
            >
              Describe your launch
              <ArrowRight size={20} aria-hidden="true" />
            </button>
          </footer>
        </>
      )}
    </>
  );
}

interface HomeProps {
  brief: string;
  setBrief: (b: string) => void;
  campaign: Campaign | null;
  problem: { p: Problem; retry?: (patch: Patch) => void } | null;
  pool: { n: number; simulated: boolean } | null;
  onSubmit: (brief: string, answers?: { budget_inr?: number; product_category?: string }) => Promise<void>;
  onOpen: (id: string) => void;
}

/** The question is whose followers to reach, so the choices are named after people, not products. */
const AUDIENCES: Record<string, string> = {
  campus_lifestyle: "Students",
  tech_gadgets: "Tech fans",
  fitness_wellness: "Fitness fans",
  beauty_skincare: "Skincare and beauty fans",
  mens_grooming: "Men into grooming and style",
  comedy_entertainment: "Comedy fans",
};

function Home({ brief, setBrief, campaign, problem, pool, onSubmit, onOpen }: HomeProps) {
  const [recents, setRecents] = useState(readRecents);
  const [busy, setBusy] = useState(false);
  const [answers, setAnswers] = useState<{ budget_inr?: number; product_category?: string }>({});
  const input = useRef<HTMLTextAreaElement>(null);
  const questions = campaign?.status === "needs_clarification" ? campaign.follow_up_questions : [];

  const go = async (next = answers) => {
    if (!brief.trim()) return input.current?.focus();
    setBusy(true);
    await onSubmit(brief.trim(), next);
    setBusy(false);
  };
  const answer = (field: string, value: string | number) => {
    const next = { ...answers, [field]: value };
    setAnswers(next);
    if (questions.every((q) => q.field in next)) void go(next);
  };

  return (
    <main className="home">
      <div className="ask-side">
        <p className="mark">
          <Logo />
        </p>
        <h1>Know which creators deserve your budget</h1>
        <p className="lead">Describe your launch. You get one plan: who to pay, how much, and why.</p>
        <form
          className="brief"
          onSubmit={(e) => {
            e.preventDefault();
            void go();
          }}
        >
          <label htmlFor="brief" className="sr">
            Your launch, in your own words
          </label>
          <textarea
            id="brief"
            ref={input}
            autoFocus
            rows={3}
            maxLength={2000}
            value={brief}
            placeholder="A sunscreen for college students. We have ₹10 lakh."
            onChange={(e) => (setBrief(e.target.value), setAnswers({}))}
            onKeyDown={(e) => {
              if (e.key === "Enter" && !e.shiftKey && !e.nativeEvent.isComposing) {
                e.preventDefault();
                void go();
              }
            }}
          />
          {questions.map((q) => (
            <fieldset key={q.field} className="question">
              <legend>{q.question}</legend>
              <div className="picks">
                {q.options.map((o) => (
                  <button
                    key={o}
                    type="button"
                    aria-pressed={answers[q.field] === o}
                    onClick={() => answer(q.field, o)}
                  >
                    {typeof o === "number" ? rupees(o) : (AUDIENCES[o] ?? sentence(o))}
                  </button>
                ))}
                {q.field === "budget_inr" && <OtherBudget onPick={(n) => answer("budget_inr", n)} />}
              </div>
            </fieldset>
          ))}
          {questions.length === 0 && (
            <button className="main" disabled={busy}>
              {busy ? "Reading your brief…" : "Make my plan"}
              <ArrowRight size={20} aria-hidden="true" />
            </button>
          )}
        </form>
        {problem && <Trouble {...problem} />}
        {!brief && (
          <div className="examples">
            <span>Try</span>
            {EXAMPLES.map(([label, text]) => (
              <button key={label} onClick={() => (setBrief(text), input.current?.focus())}>
                {label}
              </button>
            ))}
          </div>
        )}
        {recents.length > 0 && !brief && (
          <section className="recents">
            <h2>Pick up where you left off</h2>
            <ul>
              {recents.map((r) => (
                <li key={r.planId}>
                  <button onClick={() => onOpen(r.planId)}>
                    <b>{r.brief}</b>
                    <small>
                      {shortRupees(r.budget)} for about {count(r.views)} views
                    </small>
                  </button>
                  <button className="x" aria-label={`Remove “${r.brief}” from this list`} onClick={() => setRecents(forget(r.planId))}>
                    <X size={18} aria-hidden="true" />
                  </button>
                </li>
              ))}
            </ul>
          </section>
        )}
      </div>
      {pool && (
        <p className="foot">
          <b>Every dot is one of {plural(pool.n, "creator")}.</b> Only a few should get your money.
          {pool.simulated && " Demo mode: these creators are invented."}
        </p>
      )}
    </main>
  );
}

function OtherBudget({ onPick }: { onPick: (n: number) => void }) {
  const [lakh, setLakh] = useState("");
  const value = Math.round(+lakh * 1e5);
  const ok = value >= 50_000 && value <= 5e7;
  return (
    <span className="other">
      ₹
      <input
        id="other-budget"
        inputMode="decimal"
        aria-label="Another budget, in lakh"
        placeholder="Other"
        value={lakh}
        onChange={(e) => setLakh(e.target.value.replace(/[^\d.]/g, ""))}
        onKeyDown={(e) => {
          if (e.key === "Enter") {
            e.preventDefault();
            if (ok) onPick(value);
          }
        }}
      />
      lakh
      <button type="button" disabled={!ok} onClick={() => onPick(value)}>
        Use
      </button>
    </span>
  );
}

function Working({ brief, stages, onCancel }: { brief: string; stages: Stages; onCancel: () => void }) {
  const { pool, influencer_intel: intel, trend_scout: trend, campaign_auditor: audit, guardrails, optimizer } = stages;
  const rising = trend?.rising?.[0];
  const steps: [string, string | null, number?][] = [
    ["Forecasting views", intel ? `${plural(intel.creators ?? 0, "creator")} forecast${intel.degraded ? " from saved results" : ""}` : null, intel?.ms],
    [
      "Reading topic trends",
      trend
        ? rising
          ? `${plural(trend.topics!, "topic")} read, ${words(rising.topic_slug)} rising fastest`
          : `${plural(trend.topics!, "topic")} read, none rising sharply`
        : null,
      trend?.ms,
    ],
    ["Checking fit and reliability", audit ? (guardrails ? `${guardrails.eligible} are right for this launch` : "Checked everyone") : null, audit?.ms],
    ["Fitting the budget", optimizer ? `${plural(optimizer.creators!, "creator")}, ${plural(optimizer.posts!, "post")}` : null, optimizer?.ms],
  ];
  return (
    <main className="working" aria-busy="true">
      <div className="column">
        <h1>{pool?.creators ? `Choosing from ${plural(pool.creators, "creator")}` : "Opening your plan"}</h1>
        {brief && <p className="lead">{brief}</p>}
        {pool && (
          <ol className="steps" aria-live="polite">
            {steps.map(([label, done, ms]) => (
              <li key={label} data-done={done !== null}>
                {done ?? label}
                {done && ms !== undefined && <small>{(ms / 1000).toFixed(1)} s</small>}
              </li>
            ))}
          </ol>
        )}
        <button className="quiet" onClick={onCancel}>
          Go back
        </button>
      </div>
    </main>
  );
}
