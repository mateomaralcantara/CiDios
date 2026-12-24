// La campanita que avisa de que alguien pide la palabra. Se genera en el navegador: no hay archivo de sonido.
let context: AudioContext | null = null;

export function chime() {
  try {
    context ??= new AudioContext();
    void context.resume();
    const now = context.currentTime;
    ([[1318.5, 0], [1760, 0.16]] as const).forEach(([freq, at]) => {
      const osc = context!.createOscillator(), gain = context!.createGain();
      osc.type = "sine"; osc.frequency.value = freq;
      gain.gain.setValueAtTime(0.0001, now + at);
      gain.gain.exponentialRampToValueAtTime(0.18, now + at + 0.02);
      gain.gain.exponentialRampToValueAtTime(0.0001, now + at + 0.9);
      osc.connect(gain).connect(context!.destination);
      osc.start(now + at); osc.stop(now + at + 1);
    });
  } catch { /* sin sonido en este navegador: la mano levantada se sigue viendo */ }
}
