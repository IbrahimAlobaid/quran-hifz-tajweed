import assert from "node:assert/strict";
import { test } from "node:test";
import { Player } from "../js/player.js";

// Advance the media clock explicitly, without a browser or a real recording.
globalThis.requestAnimationFrame = () => 1;
globalThis.cancelAnimationFrame = () => {};

class AudioStub extends EventTarget {
  currentTime = 0;
  paused = true;
  getAttribute(name) { return this[name]; }
  load() {}
  async play() { this.paused = false; }
  pause() { this.paused = true; }
}

function setup(numbers, opts = {}) {
  const audio = new AudioStub();
  const player = new Player(audio);
  const errors = [], done = [];
  player.addEventListener("error", (e) => errors.push(e.detail.message));
  player.addEventListener("done", () => done.push(true));
  player.load({ verses: numbers.map((n) => ({
    n, from: (n - 1) * 1000, to: n * 1000, segs: [],
  })) }, "surah.mp3");
  player.setRange(1, 3);
  player.setOptions(opts);
  return { player, audio, errors, done };
}

test("missing first or manually selected timing reports the ayah, then a valid jump works", async () => {
  const { player, audio, errors } = setup([2]);
  await player.play();
  assert.match(errors[0], /١/);
  player.jump(2);
  assert.equal(audio.currentTime, 1);
  assert.equal(audio.paused, false);
  player.jump(3);
  assert.match(errors[1], /٣/);
  assert.equal(audio.paused, true);
});

test("a missing middle timing stops audio without skipping, waiting or reporting completion", async () => {
  const { player, audio, errors, done } = setup([1, 3], { gap: "x1" });
  await player.play();
  audio.currentTime = 1;
  player._tick();
  assert.equal(player.playing, false);
  assert.equal(audio.paused, true);
  assert.equal(player.inGap, false);
  assert.equal(player.cur, 2);
  assert.match(errors[0], /٢/);
  assert.deepEqual(done, []);
  player.next();
  assert.equal(audio.currentTime, 2);
  assert.equal(player.playing, true);
});

test("a missing start on range repeat is not treated as completion", () => {
  const { player, errors, done } = setup([2, 3], { rangeRepeat: 2 });
  player.jump(3);
  player._onAyahEnd();
  assert.match(errors[0], /١/);
  assert.equal(player.playing, false);
  assert.equal(done.length, 0);
});

test("valid timings keep ayah and range repetitions and finish once", async () => {
  const { player, audio, errors, done } = setup([1, 2, 3], { ayahRepeat: 2, rangeRepeat: 2 });
  await player.play();
  for (const n of [1, 1, 2, 2, 3, 3, 1, 1, 2, 2, 3, 3]) {
    assert.equal(player.cur, n);
    audio.currentTime = n;
    player._tick();
  }
  assert.equal(player.playing, false);
  assert.equal(done.length, 1);
  assert.deepEqual(errors, []);
});

test("per-ayah recordings with unknown durations work without word segments", async () => {
  const { player, audio, errors } = setup([]);
  player.load({ per_ayah: true, verses: [1, 2].map((n) => ({ n, from: 0, to: 0, url: n + ".mp3", segs: [] })) });
  player.setRange(1, 2);
  await player.play();
  assert.equal(audio.src, "1.mp3");
  audio.dispatchEvent(new Event("ended"));
  assert.equal(audio.src, "2.mp3");
  assert.deepEqual(errors, []);
});
