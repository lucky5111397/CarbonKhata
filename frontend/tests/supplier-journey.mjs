import assert from 'node:assert/strict'
import { randomUUID } from 'node:crypto'
import { createRequire } from 'node:module'

// Run against a dedicated local preview and disposable API started with APP_ENV=test.
const [frontendArg, apiArg] = process.argv.slice(2)
assert.ok(frontendArg && apiArg, 'Provide the preview and API origins as arguments.')
const frontend = localOrigin(frontendArg)
const api = localOrigin(apiArg)
assert.notEqual(frontend, api, 'Use the independent preview and API origins.')

function localOrigin(value) {
  const url = new URL(value)
  assert.equal(url.hostname, '127.0.0.1')
  assert.equal(url.href, url.origin + '/')
  return url.origin
}

const health = await fetch(api + '/health')
assert.equal(health.status, 200)
assert.equal((await health.json()).environment, 'test', 'Only a disposable test API is supported.')

const require = createRequire(import.meta.url)
const { chromium } = require(process.env.CARBONKHATA_PLAYWRIGHT || 'playwright')
const browser = await chromium.launch()
try {
  const context = await browser.newContext({ viewport: { width: 390, height: 844 } })
  const page = await context.newPage()
  const optimizeRequests = []
  const optimizeResponses = []
  page.on('request', (request) => {
    if (request.url() === api + '/api/planning/optimize') optimizeRequests.push(request)
  })
  page.on('response', (response) => {
    if (response.url() === api + '/api/planning/optimize') optimizeResponses.push(response.status())
  })

  await page.goto(frontend)
  await page.getByRole('tab', { name: 'Sign Up', exact: true }).click()
  await page.locator('#signup-name').fill('Supplier QA')
  await page.locator('#signup-org').fill('Isolated Supplier QA')
  await page.locator('#signup-email').fill(`supplier-qa-${randomUUID()}@example.com`)
  await page.locator('#signup-password').fill(randomUUID())
  await page.locator('#signup-facility').fill('Supplier Test Plant')
  const signup = page.waitForResponse(api + '/api/auth/signup')
  await page.getByRole('button', { name: 'Create workspace', exact: true }).click()
  const signupResponse = await signup
  assert.equal(signupResponse.status(), 201)
  const auth = await signupResponse.json()
  assert.equal(auth.active_org.is_demo_sandbox, false)
  assert.equal(auth.active_org.electricity_tariff_inr, null)
  await page.waitForURL('**/#/onboarding')

  const options = page.waitForResponse((response) => response.url().startsWith(api + '/api/planning/options'))
  await page.goto(frontend + '/#/upgrades')
  assert.deepEqual(await (await options).json(), [])
  const tariff = page.getByLabel('Electricity tariff (₹/kWh)', { exact: true })
  assert.equal(await tariff.inputValue(), '')
  try {
    await page.getByText('Enter your electricity tariff to calculate a plan.', { exact: true }).waitFor({ timeout: 5000 })
  } catch {
    assert.equal(optimizeRequests.length, 0, `Planner sent requests without a tariff. HTTP status codes: ${optimizeResponses.join(', ')}`)
    throw new Error('The planner did not show an instruction for the missing tariff.')
  }
  assert.equal(optimizeRequests.length, 0)
  console.log('PASS empty workspace displays the tariff instruction without sending an optimisation request')
} finally {
  await browser.close()
}
