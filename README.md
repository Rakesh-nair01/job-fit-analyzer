# job-fit-analyzer

**AI-powered tool that scores a resume against a job description, requirement by requirement, and refuses to credit experience the resume doesn't actually show.**

Paste in a job description and a resume. You get a fit score, a table of every requirement marked *Met*, *Partial* or *Gap* with quoted evidence, the must-have gaps most likely to fail screening, and honest next steps.

## Why I built this

During my own job search I kept doing the same analysis by hand: list the requirements, find the proof in my resume, decide what's missing, and tailor the resume without overstating anything. AI tools sped that up, but they had a habit of being *too* helpful, "finding" experience that wasn't there or suggesting claims I couldn't back up in an interview.

So the product question became: **how do you get the speed of an LLM without its tendency to embellish?** This project is my answer.

## How it works

```
Job description ──► 1. Extract requirements ──► 2. Assess each one ──► 3. Verify evidence ──► 4. Score & report
                       (must vs preferred)         against the resume      (quote check)         (Markdown)
```

1. **Extract requirements.** Claude turns the posting into a list of distinct requirements, each tagged *must* or *preferred* (based on words like "required", "nice to have", "plus").
2. **Assess fit.** For each requirement, Claude decides *Met / Partial / Gap* and must support it with **verbatim quotes** from the resume.
3. **Verify evidence (the guardrail).** Every quote is checked against the resume text in code. Quotes that can't be found are thrown away, and the requirement is downgraded. A model can't talk its way to a "Met".
4. **Score and report.** Must-haves count double. Must-have gaps are flagged as likely screening risks.

## Product decisions

| Decision | Why |
|---|---|
| Evidence must be quoted verbatim, then checked in code | Turns "trust the model" into "check the model". It's the main defence against hallucinated experience. |
| Unverifiable evidence downgrades the status | Wrong answers should fail safe: a false "Gap" costs a minute of review, a false "Met" can cost an interview. |
| Must-haves weigh 2x; must-have gaps shown separately | Mirrors how screening works: one missing hard requirement can outweigh several nice-to-haves. |
| Suggestions may only reword existing content or propose learning | The tool helps you present what's true, not invent what isn't. |
| Temperature 0 and strict JSON output | Repeatable results that can be parsed and tested. |
| An offline keyword baseline | Lets anyone try the tool without an API key, and gives a baseline to measure the LLM against. |

## Example

The [`examples/`](examples/) folder has a fictional job description and a fictional resume. Here's an excerpt of the **offline baseline** report ([full report](examples/sample_report_offline.md)):

| # | Requirement | Priority | Status | Evidence from resume |
|---|---|---|---|---|
| R1 | 5+ years of product management experience in B2B SaaS | must | Met | "Own the roadmap for a B2B SaaS invoicing product used by 2,000 small businesses." |
| R2 | Proven track record improving product adoption and activation | must | Partial | "Improved product adoption 35% by redesigning onboarding for new merchant accounts." |
| R4 | Experience running A/B tests and experiments | must | Gap | — |

The baseline scores this candidate **43/100**, which is too harsh: "Improved product adoption 35%" plainly meets R2, but shares too few keywords to be marked *Met*. Keyword matching can't understand meaning. That gap is exactly what the Claude mode is for, while the quote check keeps it honest.

## Quick start

Requires Python 3.10+.

```bash
git clone https://github.com/Rakesh-nair01/job-fit-analyzer.git
cd job-fit-analyzer
pip install -r requirements.txt

# Try it without an API key (keyword baseline)
python -m job_fit --jd examples/sample_job_description.txt --resume examples/sample_resume.txt --offline

# Full AI analysis with Claude
export ANTHROPIC_API_KEY=your-key-here
python -m job_fit --jd my_job.txt --resume my_resume.txt --out report.md
```

Use plain-text files for the job description and resume. Choose a different Claude model with `--model` or the `JOBFIT_MODEL` environment variable.

## Testing and evaluation

```bash
pip install pytest
python -m pytest
```

The tests run without an API key. They cover the scoring rules, the evidence check, and an end-to-end run with a fake Claude client that deliberately returns an **invented quote**, confirming the guardrail removes it and downgrades the requirement.

**Measuring quality.** The next step is a small labelled set: real job descriptions and resumes with a human-judged status for each requirement. That makes it possible to compare the Claude mode against the baseline on agreement with human judgment, the false-"Met" rate (the costly error), and how often the quote check fires.

## Limitations

- It judges what the resume **says**, not the person. Experience that isn't written down shows up as a gap, by design.
- Plain-text input only for now (no PDF or Word parsing).
- The quote check proves a quote exists, not that it truly supports the requirement. Final judgment still sits with a human reviewer.
- Don't paste resumes you don't have permission to share into any third-party AI service.

## Roadmap

- [ ] PDF and Word resume input
- [ ] Labelled evaluation set and accuracy report
- [ ] Side-by-side comparison of multiple job descriptions
- [ ] Simple web interface

## About

Built by **Rakesh Prabhakaran Nair**, a product leader working on AI-enabled B2B SaaS and fintech products. I designed the product and guardrails, and built it with Claude as an AI coding partner. [LinkedIn](https://linkedin.com/in/rakeshpnair)

Licensed under the [MIT License](LICENSE).
