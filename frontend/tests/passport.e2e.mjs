// Run with a disposable CarbonKhata API and a local frontend preview.
// Set CK_E2E_API_URL, CK_E2E_APP_URL, and CK_E2E_PLAYWRIGHT when Playwright is installed outside frontend.
import assert from 'node:assert/strict'
import { randomUUID } from 'node:crypto'
import { createRequire } from 'node:module'

const require = createRequire(import.meta.url)
const { chromium } = require(process.env.CK_E2E_PLAYWRIGHT || 'playwright')
const api = new URL(process.env.CK_E2E_API_URL)
const app = new URL(process.env.CK_E2E_APP_URL)
for (const url of [api, app]) {
  assert.equal(url.hostname, '127.0.0.1', 'Use a disposable local service')
}
const health = await fetch(new URL('/health', api))
assert.equal((await health.json()).environment, 'test', 'Use a synthetic test API')

const fixtureId = randomUUID().slice(0, 8)
const password = `SyntheticPassword!${fixtureId}`
const plantName = `Passport QA Plant ${fixtureId}`
const privateBillMarker = `PRIVATE-BILL-${fixtureId}`

async function call(session, method, path, status, data) {
  const headers = {}
  if (method !== 'GET') {
    const csrf = await session.get(new URL('/api/auth/csrf', api).href)
    assert.equal(csrf.status(), 200)
    headers['X-CSRF-Token'] = (await csrf.json()).csrf_token
  }
  const response = await session.fetch(new URL(`/api${path}`, api).href, { method, data, headers })
  assert.equal(response.status(), status, `${method} ${path.split('?')[0]}`)
  return response.json()
}

async function signup(session, role) {
  const email = `${role.toLowerCase()}-${fixtureId}@example.com`
  const auth = await call(session, 'POST', '/auth/signup', 201, {
    email,
    password,
    full_name: `${role} Reviewer`,
    org_name: `Passport QA ${role} ${fixtureId}`,
    language: 'en',
  })
  return { email, orgId: auth.active_org.id }
}

const browser = await chromium.launch()
try {
  const supplier = await browser.newContext()
  const buyer = await browser.newContext({ viewport: { width: 390, height: 844 } })
  await signup(supplier.request, 'Supplier')
  const { email: buyerEmail, orgId: buyerOrgId } = await signup(buyer.request, 'Buyer')
  const facility = await call(supplier.request, 'POST', '/orgs/facilities', 201, {
    name: plantName,
    code: 'QA-01',
    state: 'Uttar Pradesh',
    industry: 'Metal Fabrication',
  })
  const period = await call(supplier.request, 'POST', '/orgs/periods', 201, {
    facility_id: facility.id,
    label: 'Passport QA period',
    start_date: '2026-01-01',
    end_date: '2026-12-31',
    production_quantity: 1000,
    production_unit: 'kg',
  })
  const factor = await call(supplier.request, 'POST', '/factors/', 201, {
    code: 'electricity_qa', activity: 'electricity', scope: 2, category: 'electricity',
    unit: 'kWh', year: 2026, value: 1, version_tag: 'QA v1',
    source_citation: 'Synthetic QA fixture', effective_from: '2026-01-01',
  })
  await call(supplier.request, 'PATCH', `/factors/${factor.id}/review`, 200, { review_status: 'approved' })
  const record = await call(supplier.request, 'POST', '/ledger/records', 201, {
    facility_id: facility.id, period_id: period.id, record_kind: 'electricity',
    activity_name: 'Grid Electricity', fuel_or_material_type: 'electricity',
    quantity: 800, original_unit: 'kWh', document_number: privateBillMarker,
  })
  await call(supplier.request, 'PATCH', `/ledger/records/${record.id}`, 200, {
    version: record.version, review_status: 'approved',
  })
  const calc = await call(supplier.request, 'GET', `/ledger/calculate?facility_id=${facility.id}&period_id=${period.id}`, 200)
  assert.equal(Number(calc.total_tco2e), 0.8)
  let report = await call(supplier.request, 'POST', '/reports/', 201, {
    facility_id: facility.id, period_id: period.id, title: 'Passport QA report', report_type: 'buyer_report',
  })
  const reportPath = `/reports/${report.id}`
  for (const target_status of ['ready_for_approval', 'approved', 'shared']) {
    report = await call(supplier.request, 'POST', `${reportPath}/transition`, 200, { target_status, version: report.version })
  }
  const relationship = await call(supplier.request, 'POST', '/orgs/buyer-relationships', 201, {
    buyer_label: 'Passport QA buyer', buyer_org_id: buyerOrgId,
  })
  await call(supplier.request, 'PATCH', `/orgs/buyer-relationships/${relationship.id}`, 200, { status: 'approved' })
  await call(supplier.request, 'POST', `${reportPath}/grants`, 201, {
    buyer_relationship_id: relationship.id, buyer_org_id: buyerOrgId,
  })
  const passport = await call(supplier.request, 'POST', `${reportPath}/passport`, 201, {
    consented_extra_fields: ['evidence_coverage_summary'],
  })
  const verifyUrl = new URL(`/#/passport/${passport.reference_code}`, app).href
  const verifyPath = `/api/reports/passport/verify/${passport.reference_code}`
  const page = await buyer.newPage()
  const pageErrors = []
  page.on('pageerror', (error) => pageErrors.push(error.message))
  await call(buyer.request, 'POST', '/auth/logout', 200)
  await page.goto(verifyUrl)
  const form = page.locator('form').filter({ has: page.getByLabel('Password', { exact: true }) })
  await form.getByLabel('Work email', { exact: true }).fill(buyerEmail)
  await form.getByLabel('Password', { exact: true }).fill(password)
  const firstResponse = page.waitForResponse((response) => new URL(response.url()).pathname === verifyPath)
  await form.getByRole('button', { name: 'Sign in', exact: true }).click()
  const firstVerification = await firstResponse
  assert.equal(firstVerification.status(), 200)
  assert.match(firstVerification.headers()['cache-control'], /no-store/)
  const { report_payload, extra_fields } = await firstVerification.json()
  assert.equal(Object.keys(report_payload).length, 20)
  assert.deepEqual(Object.keys(extra_fields), ['evidence_coverage_summary'])
  assert.ok(!JSON.stringify({ report_payload, extra_fields }).includes(privateBillMarker))
  await page.getByRole('heading', { name: 'Active & Valid', exact: true }).waitFor()
  await page.getByText(plantName, { exact: true }).waitFor()
  assert.equal(page.url(), verifyUrl)
  assert.equal(await page.getByText('[object Object]', { exact: false }).count(), 0)
  console.log('PASS: buyer signs in through Passport link and sees only the approved report fields')

  await call(supplier.request, 'POST', `/reports/passport/${passport.id}/revoke`, 200, { reason: 'Synthetic QA revocation' })
  await page.getByRole('heading', { name: 'Revoked', exact: true }).waitFor({ timeout: 22_000 })
  assert.equal(await page.getByRole('heading', { name: 'Active & Valid', exact: true }).count(), 0)
  assert.equal(await page.getByText(plantName, { exact: true }).count(), 0)
  assert.equal(page.url(), verifyUrl)
  assert.deepEqual(pageErrors, [])
  console.log('PASS: open Passport rechecks itself and removes the report after revocation')
} finally {
  await browser.close()
}
