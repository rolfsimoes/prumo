# The blind test of llms.txt

`llms.txt` is the map that an agent reads first when it arrives in a repo. The test tells whether an agent that reads only this map can find its way in the whole project. Run it at the final review of a plan that changes a package deeply: a new command, a new rule, a new part, a new way to install or run it. A small fix needs no new test.

The file follows the llms.txt format (https://llmstxt.org/): an H1, a short summary in a blockquote, a few short notes, then sections of links. It is an index: each entry points to the file or section that holds the detail, and the notes hold only the few facts that every agent needs, each with a pointer.

## Who does what

Two agents take part, and the author of the change is neither of them:

- The examiner reads the whole project and writes the questions and the answer key. A strong model does it well.
- The reader gets only `llms.txt` and the questions, and answers. A small model is the right test: it shows what the map gives to an agent that knows nothing else.
- The examiner grades the answers.

The author never writes the questions. Questions from the author ask only what the author knows is in the map, so the test only confirms the last change.

## Steps

1. The examiner reads the whole project: code, rules, docs, workflows and tests. It writes the questions from the project, not from `llms.txt`, so the test also finds what the map leaves out. About 40 questions cover the purpose and the parts of the project, how to install, run and release it, its rules and checks, its tests, and what runs where. About a third are tasks ("You must add X: which files do you edit?"). For each question the key gives the answer, the source (file and line), and whether `llms.txt` holds it now.
2. Only the questions go to the reader, in a file of their own. The reader runs in a session of its own, started in a folder that holds only copies of `llms.txt` and the questions, and no copy of the repo. An agent that the author's session starts is not blind: the agent tool loads the agent files of the repo (`AGENTS.md`, `CLAUDE.md`) into its context by itself, even when the agent starts outside the repo folder. The reader answers each question from `llms.txt`, gives the lines it used, and when `llms.txt` does not hold the answer, says where in the project it would look.
3. The examiner grades each answer on two scores: the content (right, partly, wrong or missing), and for an incomplete answer the pointer (did the reader name the right place to look). It also says why an answer fails: `llms.txt` is wrong, `llms.txt` leaves it out, or the reader did not put two lines together.
4. Fix `llms.txt`: correct a wrong fact first, then a wrong or missing pointer, then add a short note only for a fact that every agent needs. A checker that did not write the fix reads each new line against the code before it is committed: a note with a wrong fact does more harm than a missing note.
5. Run the questions again with a new reader, in a new session as in step 2, to see the fix work. A score that rises on the same questions partly shows only that those gaps were filled; a new examiner with new questions measures the map again.

## What to keep

Keep no answer key in the repo. A reader that follows the links of `llms.txt` can read it, and the key ages with the code. Write the questions again at the next deep change. The score and the fixes go in the pull request of the change.
