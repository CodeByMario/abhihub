import fs from 'node:fs';

export default async function run(page, ui) {
  const out = [];
  const shots = process.env.TEMP + '\\';

  async function activate(id) {
    await page.evaluate((sid) => {
      document.querySelectorAll('.st-section').forEach(s => s.classList.remove('active'));
      const el = document.getElementById('section-' + sid);
      if (el) el.classList.add('active');
      document.querySelectorAll('#settingsNav .st-nav-item').forEach(n => {
        n.classList.toggle('active', n.dataset.section === sid);
      });
      window.scrollTo(0, 0);
    }, id);
    await page.waitForTimeout(450);
  }

  const sections = ['study-credits', 'payout', 'notifications', 'ai-assistant', 'app'];

  for (const s of sections) {
    await activate(s);
    await page.screenshot({ path: shots + `sec_${s}.png`, fullPage: true });
    const info = await page.evaluate(() => {
      const active = document.querySelector('.st-section.active');
      const card = active && active.querySelector('.st-card');
      const btn = active && active.querySelector('.st-btn');
      const input = active && active.querySelector('.st-form-input, .st-form-select');
      const cs = (el) => el ? getComputedStyle(el) : null;
      return {
        id: active && active.id,
        cardRadius: card ? cs(card).borderRadius : null,
        cardShadow: card ? cs(card).boxShadow : null,
        btnH: btn ? Math.round(btn.getBoundingClientRect().height) : null,
        btnRadius: btn ? cs(btn).borderRadius : null,
        inputH: input ? Math.round(input.getBoundingClientRect().height) : null,
        inputFont: input ? cs(input).fontSize : null,
        overflowX: document.documentElement.scrollWidth > window.innerWidth + 1,
        docW: document.documentElement.scrollWidth,
        winW: window.innerWidth,
      };
    });
    out.push({ section: s, ...info });
  }

  // Dark theme pass on the wallet screen
  await page.evaluate(() => document.documentElement.setAttribute('data-theme', 'dark'));
  await activate('payout');
  await page.waitForTimeout(300);
  await page.screenshot({ path: shots + 'sec_payout_dark.png', fullPage: true });

  // Mobile pass
  await page.evaluate(() => document.documentElement.setAttribute('data-theme', 'light'));
  await page.setViewportSize({ width: 390, height: 844 });
  await activate('my-account');
  await page.waitForTimeout(400);
  await page.screenshot({ path: shots + 'mobile_list.png' });
  const mobile = await page.evaluate(() => {
    const nav = document.querySelector('.st-nav-item');
    const input = document.querySelector('.st-section.active .st-form-input');
    return {
      navRowH: nav ? Math.round(nav.getBoundingClientRect().height) : null,
      inputFont: input ? getComputedStyle(input).fontSize : null,
      overflowX: document.documentElement.scrollWidth > window.innerWidth + 1,
    };
  });

  return { sections: out, mobile, screenshots: sections.map(s => shots + `sec_${s}.png`) };
}
