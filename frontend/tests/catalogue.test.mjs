import test from 'node:test'
import assert from 'node:assert/strict'
import { readCatalogue } from '../src/api.js'
import {
  artPath, categories, creditLabel, highlights, movieFacts, movieFilters,
  pageNumber, personLink, selection, yearError,
} from '../src/catalogue.js'

test('queries accept only known fields, removing blanks and preserving zero', () => {
  const params = new URLSearchParams({ q: '  Çağrı ', country: ' ', min_rating: '0', fake: 'drop' })
  assert.deepEqual(selection(params, movieFilters), { q: 'Çağrı', min_rating: '0' })
})

test('range checks are numeric', () => {
  assert.ok(yearError({ min_year: '2000', max_year: '999' }))
  assert.equal(yearError({ min_year: '1980', max_year: '1980' }), '')
  assert.equal(yearError({ max_year: '1995' }), '')
})

test('page parsing respects server limits', () => {
  for (const page of ['2.2', '-3', '0', 'x', '10001']) {
    assert.equal(pageNumber(new URLSearchParams({ page })), 1)
  }
  assert.equal(pageNumber(new URLSearchParams({ page: 10000 })), 10000)
})

test('art and highlights never add films absent from the result', () => {
  assert.deepEqual(highlights([]), [])
  const other = { id: '1' }
  const film = { tmdb_id: 438631 }
  assert.deepEqual(highlights([other, film]), [film, other])
  assert.equal(artPath(other), null)
  assert.notEqual(artPath(film, true), artPath(film))
})

test('roles point to distinct profiles and keep character names', () => {
  const person = { id: '42' }
  assert.equal(personLink(person), '/kisiler/profil/42')
  assert.equal(personLink(person, 'cast'), '/kisiler/oyuncular/42')
  assert.equal(personLink(person, 'director'), '/kisiler/yonetmenler/42')
  assert.equal(creditLabel({ role: 'cast', character: 'Ada' }), 'Ada')
  assert.equal(creditLabel({ role: 'director' }), 'Yönetmen')
  assert.equal(Object.keys(categories).length, 6)
})

test('empty and linked credits stay distinct', () => {
  const director = { id: '1' }, album = { id: '2' }, composer = { id: '3' }
  assert.equal(movieFacts({}).director, undefined)
  assert.deepEqual(movieFacts({
    credits: [{ role: 'director', person: director }],
    music: [{ soundtrack: album }, { relation_type: 'composer', artist: composer }],
  }), { director, album, composer })
})

test('GET requests encode Turkish, punctuation and spaces as one search term', async t => {
  const q = 'Yüzük & ? #1'
  const fake = { items: [], total: 0 }
  t.mock.method(globalThis, 'fetch', async (path, options) => {
    const [route, params] = path.split('?')
    assert.equal(route, '/api/v1/search')
    assert.deepEqual([...new URLSearchParams(params)], [['q', q]])
    assert.equal(options.credentials, 'omit')
    assert.equal(options.redirect, 'error')
    assert.equal(options.method ?? 'GET', 'GET')
    return Response.json(fake)
  })
  assert.deepEqual(await readCatalogue('search', { q }), fake)
})

test('reject malformed paths before making any request', async t => {
  const spy = t.mock.method(globalThis, 'fetch', () => assert.fail('unexpected request'))
  for (const path of ['other', '/movies', '../people', 'books/../movies', 'movies/a?x=1']) {
    await assert.rejects(readCatalogue(path), { status: 422 })
  }
  assert.equal(spy.mock.callCount(), 0)
})

test('never expose raw server errors or accept invalid result types', async t => {
  const replies = [new Response('private', { status: 503 }), new Response('private'), Response.json({})]
  t.mock.method(globalThis, 'fetch', async () => replies.shift())
  for (const status of [503, 502, 502]) {
    await assert.rejects(readCatalogue('movies'), e => e.status === status && !e.message.includes('private'))
  }
})

test('moving away cancels a pending request', async t => {
  const controller = new AbortController()
  t.mock.method(globalThis, 'fetch', async (_, { signal }) => {
    signal.throwIfAborted()
  })
  controller.abort()
  await assert.rejects(readCatalogue('actors/1', null, controller.signal), { name: 'AbortError' })
})
