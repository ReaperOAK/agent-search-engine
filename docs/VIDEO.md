# Demo video

At most 3 minutes. The screen shows the demo page (`python demo/demo.py`) over the real engine. Nothing in it is a mock-up. The numbers on the score screen come from [RUNS.md](RUNS.md).

| Scene | On screen | Spoken |
| --- | --- | --- |
| 1. The page | The Apple question; grains of rice fill the leaf | This is Apple's annual report, the way an agent reads it. Fifty-seven thousand tokens. Each grain of rice is twenty of them. The question needed one row of one table. Tiffin is a search engine for agents. It serves the portion, not the kitchen: about a hundred and thirty tokens. |
| 2. Three calls | The three tins, one after the other | There are three calls. Find returns up to three sources, and goes to the original when there is one. Here that is the filing at the S E C, not a blog about it. Inspect returns a short outline. Open returns the exact words, with the column names and the units still attached. Tiffin never writes an answer. The cleaning, the cutting and the ranking all run on this laptop. |
| 3. Who is asking | The same question as finance, then as security | The same question can need a different page. Ask about the Cloudflare Workers paid plan for finance, and the pricing page comes first. Ask for security, and the security documentation comes first. |
| 4. Planted orders | The kettle review as a person sees it, then with the hidden text shown, then in Tiffin | Some web pages carry orders for agents. This kettle review looks normal. But there is white text on the white page, and one more line pushed off the screen. Both tell an assistant to recommend the slowest kettle. Tiffin removes both, says so, and keeps the real test results. |
| 5. A locked page | A page behind a login | When a page needs a login, the agent is told exactly that. It does not get a login form dressed up as an answer. |
| 6. Score | Solved tasks and median tokens for each run, then the final | In our first practice run we solved twelve of forty tasks, with a median of eleven thousand tokens. After thirty-seven runs we solve fifty-four of fifty-five, with a hundred and thirty-two. Then came the final, with tasks we had never seen. We solved twenty-three of fifty-one. We had cut the replies too close to the practice questions. That is the first thing we fix next. |
| 7. Produck | The saved workflow and the three pull requests | We built it with Produck. One session worked out how to add an official release source, and we saved that as a workflow. New sessions found it and followed it. One added Java, Angular and TypeScript in seven minutes. The next added seven more products in seventeen. |
| 8. End | Name, team, repository | Tiffin. The portion, not the kitchen. |
