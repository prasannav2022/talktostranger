import { test, expect } from "@playwright/test";
import { randomUUID } from "node:crypto";

test("hosted signup requests Google with a same-site return and PKCE", async ({
  page,
}) => {
  await page.route("**/api/config", async (route) => {
    const response = await route.fetch();
    const cfg = await response.json();
    await route.fulfill({
      response,
      json: {
        ...cfg,
        local: false,
        google: true,
        email: false,
        url: "https://fixture.supabase.co",
        anon: "sb_publishable_just_a_test_value",
      },
    });
  });
  await page.route("https://fixture.supabase.co/**", (route) =>
    route.fulfill({
      status: 200,
      contentType: "text/plain",
      body: "Test provider",
    }),
  );
  await page.goto("/");
  const origin = new URL(page.url()).origin;
  await page.getByRole("button", { name: "Sign in / Sign up" }).click();
  await expect(page.getByLabel("Password")).toHaveCount(0);
  const authorize = page.waitForRequest(
    "https://fixture.supabase.co/auth/v1/authorize**",
  );
  await page.getByRole("button", { name: "Continue with Google" }).click();
  const url = new URL((await authorize).url());
  expect(url.searchParams.get("provider")).toBe("google");
  expect(url.searchParams.get("redirect_to")).toBe(origin + "/");
  expect(url.searchParams.get("code_challenge")).toBeTruthy();
});

test("country search and community rules work at phone and desktop widths", async ({
  page,
}, info) => {
  await page.goto("/");
  const picker = page.getByRole("combobox", { name: "Partner country" });
  await expect(picker).toHaveValue("");
  await expect(page.getByText("Conversation language")).toHaveCount(0);
  await expect(page.locator(".presence strong")).toHaveText(/^\d+$/);
  for (const width of [1280, 360]) {
    await page.setViewportSize({ width, height: 850 });
    await expect(
      page.getByRole("button", { name: "Start search" }),
    ).toBeInViewport();
    expect(
      await page.evaluate(() => document.documentElement.scrollWidth),
    ).toBeLessThanOrEqual(width);
    await page.screenshot({ path: info.outputPath("talk-" + width + ".png") });
    await page
      .getByRole("button", { name: "Privacy & community rules" })
      .click();
    await expect(page.getByRole("dialog")).toBeVisible();
    await page.keyboard.press("Escape");
    await expect(page.getByRole("dialog")).toBeHidden();
  }
});

test("guest starts without credentials, desktop and mobile", async ({
  page,
}) => {
  await page.goto("/");
  await page.getByRole("button", { name: "Start search" }).click();
  for (const width of [375, 1280]) {
    await page.setViewportSize({ width, height: 812 });
    await expect(page.getByLabel("Display name")).toBeVisible();
    await expect(page.getByText(/country code|allowed countries/i)).toHaveCount(
      0,
    );
    expect(
      await page.evaluate(() => document.documentElement.scrollWidth),
    ).toBeLessThanOrEqual(width);
  }
  await page.reload();
  await page.getByRole("button", { name: "Start search" }).click();
  await expect(page.getByLabel("Display name")).toBeVisible();
});
test("incompatible searches require both guests to opt in before connecting", async ({
  browser,
  baseURL,
}, info) => {
  test.skip(
    process.env.VT_BROWSER_CALL !== "1" || process.env.AUTH_MODE !== "local",
    "Use an isolated local test stack",
  );
  const pages = await Promise.all([
    browser.newPage({ baseURL, viewport: { width: 375, height: 812 } }),
    browser.newPage({ baseURL }),
  ]);
  try {
    for (const [index, p] of pages.entries()) {
      await p.goto("/");
      await p.getByRole("button", { name: "25–32" }).click();
      if (!index) {
        await p.getByLabel("Partner country").selectOption({ label: "India" });
        await p.getByRole("button", { name: "Male", exact: true }).click();
      }
      await p.getByRole("button", { name: "Start search" }).click();
      await p
        .getByLabel("Display name")
        .fill("Test " + randomUUID().slice(0, 5));
      await p
        .getByLabel(/Birthday/)
        .fill(new Date().getUTCFullYear() - 21 + "-01-01");
      await p.getByRole("button", { name: "Save profile" }).click();
      await p.getByRole("button", { name: "Start search" }).click();
      await expect(
        p.getByRole("button", { name: "Widen this search" }),
      ).toBeVisible();
    }
    for (const p of pages) {
      await expect(p.getByText("1 other person in queue")).toBeVisible({
        timeout: 10000,
      });
      await expect(
        p.getByText("No mutual match yet.", { exact: false }),
      ).toBeVisible();
      await expect(p.getByText("4 of 5 guest searches left")).toBeVisible();
    }
    await pages[0].screenshot({ path: info.outputPath("incompatible.png") });
    await pages[0].getByText("Widen this search").click();
    await expect(pages[0].getByText("Restore my filters")).toBeVisible();
    await pages[0].reload();
    await expect(pages[0].getByText("Restore my filters")).toBeVisible();
    await pages[1].getByText("Widen this search").click();
    for (const p of pages)
      await p.getByRole("button", { name: /^Accept/ }).click();
    for (const p of pages)
      await expect(p.getByRole("status")).toContainText("Connected", {
        timeout: 25000,
      });
    await pages[1].getByText("End call").click();
    await expect(pages[0].getByLabel("Partner country")).toHaveValue("IN", {
      timeout: 10000,
    });
    for (const p of pages) {
      await expect(p.getByRole("button", { name: "25–32" })).toHaveAttribute(
        "aria-pressed",
        "true",
      );
      await expect(p.getByText(/4 of 5 guest searches left/)).toBeVisible();
    }
  } finally {
    await Promise.all(pages.map((p) => p.close()));
  }
});

test("two online guests with matching countries accept and connect", async ({
  browser,
  baseURL,
}) => {
  test.skip(
    process.env.VT_BROWSER_CALL !== "1" || process.env.AUTH_MODE !== "local",
    "Use an isolated local test stack",
  );
  const pages = await Promise.all([
    browser.newPage({ baseURL }),
    browser.newPage({ baseURL }),
  ]);
  try {
    for (const p of pages) {
      await p.goto("/");
      await expect(p.getByLabel("Partner country")).toHaveValue("");
      await p.getByLabel("Partner country").selectOption({ label: "India" });
      await p.getByText("Start search").click();
      await p
        .getByLabel("Display name")
        .fill("Guest " + randomUUID().slice(0, 6));
      await p.getByLabel(/Birthday/).fill("1990-01-01");
      await p
        .getByRole("combobox", { name: "Your country", exact: true })
        .selectOption({ label: "India" });
      await p.getByText("Optional matching & privacy choices").click();
      await p.getByLabel(/Share feedback/).check();
      await p.getByRole("button", { name: "Save profile" }).click();
      await expect(p.getByLabel("Partner country")).toHaveValue("IN");
      await p.reload();
      await expect(p.getByLabel("Partner country")).toHaveValue("IN");
      await expect(p.getByText(/approval pending/i)).toHaveCount(0);
      await p.getByRole("button", { name: "Start search" }).click();
    }
    for (const p of pages)
      await p.getByRole("button", { name: /^Accept/ }).click();
    for (const p of pages)
      await expect(p.getByRole("status")).toContainText("Connected", {
        timeout: 25000,
      });
    await pages[0].getByRole("button", { name: "Mute", exact: true }).click();
    await pages[0].getByRole("button", { name: "Unmute" }).click();
    await pages[0].getByText("End call").click();
    await expect(
      pages[1].getByRole("heading", { name: /Call with/ }),
    ).toBeVisible({ timeout: 12000 });
    await pages[1].getByText("Block", { exact: true }).click();
    await expect(pages[1].getByText("User blocked.")).toBeVisible();
  } finally {
    await Promise.all(pages.map((p) => p.close()));
  }
});
