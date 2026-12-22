// Röktest av den byggda sajten (_site/) i Chromium, på dator och mobil.
// Kör: python -m vaxjo.bygg && node tests/roktest.mjs
import { createServer } from "node:http";
import { readFile } from "node:fs/promises";
import { extname, join, normalize } from "node:path";
import { chromium, devices } from "playwright";

const ROT = join(process.cwd(), "_site");
const TYPER = { ".html": "text/html; charset=utf-8", ".css": "text/css", ".js": "text/javascript", ".json": "application/json" };

const server = createServer(async (req, res) => {
  const sokvag = normalize(decodeURIComponent(new URL(req.url, "http://x").pathname)).replace(/^(\.\.[/\\])+/, "");
  const fil = join(ROT, sokvag.endsWith("/") ? sokvag + "index.html" : sokvag);
  try {
    const data = await readFile(fil);
    res.writeHead(200, { "Content-Type": TYPER[extname(fil)] || "application/octet-stream" });
    res.end(data);
  } catch {
    res.writeHead(404).end();
  }
});
await new Promise((ok) => server.listen(0, "127.0.0.1", ok));
const url = `http://127.0.0.1:${server.address().port}/`;
const data = JSON.parse(await readFile(join(ROT, "data", "annonser.json"), "utf8"));

const fel = [];
const kontroll = (villkor, text) => { if (!villkor) fel.push(text); };

const browser = await chromium.launch();
for (const [namn, kontext] of [["dator", { viewport: { width: 1280, height: 900 } }], ["mobil", devices["iPhone 13"]]]) {
  const ctx = await browser.newContext({ ...kontext, locale: "sv-SE" });
  const sida = await ctx.newPage();
  const konsol = [];
  sida.on("pageerror", (e) => konsol.push(e.message));
  sida.on("console", (m) => m.type() === "error" && konsol.push(m.text()));
  await sida.goto(url);
  await sida.waitForFunction(() => !document.querySelector("#uppdaterad").textContent.includes("Laddar"));

  kontroll((await sida.textContent("h1")).includes("Växjö"), `${namn}: rubriken saknas`);
  const antal = await sida.locator(".annons").count();
  kontroll(antal === data.annonser.length, `${namn}: visar ${antal} annonser, datafilen har ${data.annonser.length}`);
  kontroll(/\d+ av \d+/.test(await sida.textContent("#antal")), `${namn}: antalstexten saknas`);

  if (data.annonser.length) {
    await sida.selectOption("select[name=var]", "tatort");
    const tatort = await sida.locator(".annons").count();
    kontroll(tatort === data.annonser.filter((a) => a.tatort).length, `${namn}: tätortsfiltret räknar fel`);
    await sida.selectOption("select[name=var]", "kommun");
    await sida.fill("input[name=hyra]", "1");
    kontroll((await sida.locator(".annons").count()) === data.annonser.filter((a) => a.hyra !== null && a.hyra <= 1).length,
      `${namn}: hyresfiltret räknar fel`);
    await sida.fill("input[name=hyra]", "");
  }

  const bredd = await sida.evaluate(() => document.documentElement.scrollWidth - window.innerWidth);
  kontroll(bredd <= 1, `${namn}: sidan scrollar i sidled (${bredd}px)`);

  await sida.click("#flik-vardar");
  await sida.waitForFunction(() => document.querySelector("#vardar-antal").textContent.length > 0);
  kontroll(await sida.isVisible("#vy-vardar"), `${namn}: värdfliken visas inte`);
  kontroll(await sida.isHidden("#vy-lagenheter"), `${namn}: lägenhetslistan döljs inte på värdfliken`);

  kontroll(konsol.length === 0, `${namn}: fel i konsolen: ${konsol.join(" | ")}`);
  await ctx.close();
}
await browser.close();
server.close();

if (fel.length) {
  console.error("Röktestet misslyckades:\n- " + fel.join("\n- "));
  process.exit(1);
}
console.log(`Röktest OK (dator och mobil, ${data.annonser.length} annonser).`);
