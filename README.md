# job-fit-analyzer

**AI-powered tool that scores a resume against a job description, requirement by requirement, and refuses to credit experience the resume doesn't actually show.**

Add a job (a link to the posting, or a PDF/Word/text file) and upload your resume. You get a fit score, a table of every requirement marked *Met*, *Partial* or *Gap* with quoted evidence, the must-have gaps most likely to fail screening, and honest next steps.

**Tailor Resume** then rewrites your resume for that job using only facts it already contains, flags any figure that isn't in your original, and re-scores it against the same requirements so you can see the improvement.

Then, for the interview: **Interview Prep** researches the company online and gives you its *Company Culture* and *Current Trends*, a *Realistic* and an *Ambitious Expected Salary* based on your current CTC and public salary data, topics to *Prepare About*, and a 20-question *Mock Interview* (8 hard, 8 medium, 4 easy), with source links.

**Live demo: [rakesh-job-fit-analyzer.streamlit.app](https://rakesh-job-fit-analyzer.streamlit.app)**. Runs in the browser: see a finished Claude analysis instantly, or try your own job description and resume.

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

### Tailor resume

The tailored resume may reorder, reword and surface existing evidence in the job's vocabulary. It may not add employers, titles, tools, numbers or achievements. Code checks every figure against the original resume, blanks any "before" quote the original doesn't contain, and re-assesses the new version against the original requirements (with the same quote check). Requirements the resume can't support become questions for the user ("Have you worked with WordPress? If so, add…"), never invented lines.

### Reading job links

Known job boards (Greenhouse, Lever) are read through their public APIs; other career sites through the schema.org `JobPosting` data most of them publish, then the page's main text. Only public web addresses are fetched (no localhost or private networks, redirects re-checked, size and time limits). LinkedIn and Indeed block automated reading, so the app tells the user to save those pages as PDF and upload them.

### Interview prep

```
Job description ──► 1. Research (Claude + web search) ──► 2. Synthesise ──► 3. Check in code
+ current CTC          reviews, news, salary data,          salary, topics,     salary order, below-CTC flag,
                       focus areas, with source links       mock interview      8 / 8 / 4 question quota
```

Every rating and salary figure must come with a source URL. If web search isn't available on the API key, the tool says so plainly and labels the company details as unsourced.

## Product decisions

| Decision | Why |
|---|---|
| Evidence must be quoted verbatim, then checked in code | Turns "trust the model" into "check the model". It's the main defence against hallucinated experience. |
| Unverifiable evidence downgrades the status | Wrong answers should fail safe: a false "Gap" costs a minute of review, a false "Met" can cost an interview. |
| Must-haves weigh 2x; must-have gaps shown separately | Mirrors how screening works: one missing hard requirement can outweigh several nice-to-haves. |
| Suggestions may only reword existing content or propose learning | The tool helps you present what's true, not invent what isn't. |
| Strict JSON output, parsed and validated in code | Results can be checked, tested and rendered reliably. |
| Interview prep shows its sources and its warnings | Salary advice is only as good as its data. Showing the links, and flagging a figure below your current pay, keeps the person in charge of the number they ask for. |
| Mock interview quotas are enforced in code | "8 hard, 8 medium, 4 easy" is a promise to the user; missing questions are requested again rather than silently dropped. |
| Tailoring re-scores against the *same* requirements | A before/after score is only meaningful if the yardstick doesn't move. |
| New figures in a tailored resume are flagged, not trusted | An invented "+40%" is the most damaging thing an AI resume writer can do; code catches it. |
| Results stay on the page; only the tailored resume downloads | Keeps the workflow (fit → tailor → prepare) in one place, while letting people actually use the resume they tailored. |
| Tailored resume exports as Word or PDF, ATS-friendly | One column, real text, standard headings and a Calibri-compatible font (Carlito, bundled under the SIL OFL), so applicant tracking systems can read it. Word for further edits, PDF for a fixed layout. |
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

# Add interview prep (current CTC in the given currency)
python -m job_fit --jd my_job.txt --resume my_resume.txt --prep --ctc 4160000 --currency INR \
    --location "Ahmedabad, India" --prep-out prep.md
```

`--jd` takes a file (.pdf, .docx, .doc, .txt, .md) or a link; `--resume` takes a file. Choose a different Claude model with `--model` or the `JOBFIT_MODEL` environment variable.

### Web app

```bash
streamlit run streamlit_app.py
```

The web app has three tabs:
- **See a sample report:** a finished analysis of the fictional sample, ready the moment the page opens.
- **Check my fit:** add the job by link or file and upload a resume (.pdf, .docx, .doc, .txt or .md); a progress bar tracks job → resume → fit → tailor → prepare. Visitors can enter their own Anthropic API key for the AI analysis; without one, the free offline baseline runs. With a key, they can also **Tailor my resume** and generate **Interview Prep** (company, current CTC and location are the extra inputs).
- **How it works:** the method in four steps.

**Cost and safety design:** the owner's API key is used only to analyse the fixed sample report, and that result is cached, so visitors can't spend it. Tailoring and interview prep always run on the visitor's key. Visitor keys are used for a single request and never stored, inputs are capped at 20,000 characters, and results stay on the page: the only download is the tailored resume, as Word (.docx) or PDF.

**Deploying on Streamlit Community Cloud:** create an app from this repository with `streamlit_app.py` as the main file, then add `ANTHROPIC_API_KEY = "..."` under the app's **Secrets**. Never commit keys to the repository (`.streamlit/secrets.toml` is git-ignored).

## Testing and evaluation

```bash
pip install pytest
python -m pytest
```

The tests run without an API key. They cover the scoring rules, the evidence check, file uploads, the web app (run headless), and an end-to-end run with a fake Claude client that deliberately returns an **invented quote**, confirming the guardrail removes it and downgrades the requirement.

**Measuring quality.** The next step is a small labelled set: real job descriptions and resumes with a human-judged status for each requirement. That makes it possible to compare the Claude mode against the baseline on agreement with human judgment, the false-"Met" rate (the costly error), and how often the quote check fires.

## Limitations

- It judges what the resume **says**, not the person. Experience that isn't written down shows up as a gap, by design.
- PDFs with unusual layouts (columns, text in images) may extract imperfectly; the app shows the text it read so users can check. Old .doc files need `antiword` on the server (installed via `packages.txt`).
- The quote check proves a quote exists, not that it truly supports the requirement. Final judgment still sits with a human reviewer.
- Salary figures and company details come from public web sources, which can be thin or out of date, especially outside the US. Check the source links before you name a number.
- Don't paste resumes you don't have permission to share into any third-party AI service.

## Roadmap

- [x] Simple web interface (Streamlit), with PDF upload
- [x] Interview prep: company culture, trends, salary guidance, topics and a mock interview
- [x] Word (.docx, .doc) input and job links
- [x] Honest resume tailoring with before/after score
- [x] Download the tailored resume as Word or PDF
- [ ] Labelled evaluation set and accuracy report
- [ ] Side-by-side comparison of multiple job descriptions

## About

Built by **Rakesh Prabhakaran Nair**, a product leader working on AI-enabled B2B SaaS and fintech products. I designed the product and guardrails, and built it with Claude as an AI coding partner. [LinkedIn](https://linkedin.com/in/rakeshpnair)

Licensed under the [MIT License](LICENSE).
