// Reads [{profile, events, as_of}] on stdin, prints RoomCheck.trackAll for each as JSON.
const RC = require("../docs/roomcheck.js");
let input = "";
process.stdin.on("data", (c) => (input += c));
process.stdin.on("end", () => {
  const { cases, amounts } = JSON.parse(input);
  const out = {
    results: cases.map((c) => RC.trackAll(c.profile, c.events, c.as_of)),
    whatifs: cases.map((c) => RC.ACCOUNTS.map((a) => RC.whatIf(a, c.profile, c.events, c.plan, c.as_of))),
    cents: amounts.map((a) => RC.toCents(a)),
    limits: { tfsa: RC.TFSA_LIMITS, rrsp: RC.RRSP_LIMITS },
  };
  process.stdout.write(JSON.stringify(out));
});
