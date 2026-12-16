const clock = new Intl.DateTimeFormat("en-GB", {
  timeZone: "Europe/Bucharest", weekday: "short", hour: "2-digit", hourCycle: "h23"
});

function due(time) {
  const local = Object.fromEntries(clock.formatToParts(time).map(p => [p.type, p.value]));
  return ["Sat", "Sun"].includes(local.weekday) || Number(local.hour) % 3 === 0;
}

export default {
  async scheduled(controller, env) {
    if (!due(controller.scheduledTime)) return;
    if (!env.GITHUB_TOKEN) throw new Error("Missing GitHub dispatch secret");
    const response = await fetch(
      "https://api.github.com/repos/helbetmathias/brukenthal-schedule/actions/workflows/update.yml/dispatches",
      {
        method: "POST",
        redirect: "manual",
        headers: {
          "User-Agent": "brukenthal-scheduler",
          "Accept": "application/vnd.github+json",
          "Content-Type": "application/json",
          "Authorization": "Bearer " + env.GITHUB_TOKEN
        },
        body: JSON.stringify({ ref: "main", inputs: { force: false } })
      }
    );
    if (!response.ok) throw new Error("Dispatch failed with HTTP " + response.status);
    console.log(JSON.stringify({ event: "dispatch", scheduledTime: controller.scheduledTime, status: response.status }));
  }
};
