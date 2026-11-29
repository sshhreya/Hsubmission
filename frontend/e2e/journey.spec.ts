// NOT executed in this build environment (needs browsers + running stack). Run: npx playwright install && npm run e2e
import { expect, test } from "@playwright/test";

test("seeded demo journey", async ({ page }) => {
  await page.goto("http://localhost:5173/");
  await expect(page.getByText("Total customers")).toBeVisible();
  await page.getByRole("link", { name: "Customers" }).click();
  await page.getByRole("link").filter({ hasText: /\w+ \w+/ }).first().click();
  await expect(page.getByText("Order history")).toBeVisible();
  await page.goto("http://localhost:5173/workflows");
  await page.getByRole("button", { name: "Create workflow" }).click();
  await page.getByLabel("Name").fill("E2E VIP");
  await page.getByLabel("Tag").fill("vip");
  await page.getByRole("button", { name: "Create workflow" }).last().click();
  await expect(page.getByText("E2E VIP")).toBeVisible();
});
