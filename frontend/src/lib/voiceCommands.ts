/**
 * Phrases the voice layer handles itself (they never go to the AI):
 * mute / unmute listening, and the wake word "AURA".
 */

const MUTE_RE =
  /^(?:(?:hey|ok|okay)\s+)?(?:aura[\s,]+)?(?:mute|mute\s+(?:ho\s+)?ja(?:o|ao)?|mute\s+kar\s*(?:do|lo)|chup\s+(?:ho\s+)?ja(?:o|ao)?|chup\s+karo|mat\s+suno|ab\s+mat\s+suno|stop\s+listening|sunna\s+band\s+karo|so\s+ja(?:o|ao)?)[\s.!]*$|^\s*(?:خاموش(?:\s*ہو\s*جاؤ)?|میوٹ(?:\s*ہو\s*جاؤ)?)[\s.!۔]*$/i;

/** Whole-sentence commands only, so "hey AURA, what's the time?" is still a normal request. */
const UNMUTE_RE =
  /^(?:(?:hey|ok|okay|hi)\s+)?(?:aura[\s,]*)?(?:unmute|un\s*mute(?:\s+karo)?|(?:ab\s+)?(?:mujhe|mujhay|mujy|mjhe|mujhko)\s+suno|suno|wapis\s+suno|start\s+listening|wake\s+up)(?:[\s,]+aura)?[\s.!]*$|^(?:hey|ok|okay|hi)\s+aura[\s.!]*$|^\s*(?:(?:اب\s*)?(?:مجھے\s*)?سنو|ان\s*میوٹ)[\s.!۔]*$/i;

/** Speech recognition writes "AURA" in several ways. */
const WAKE_RE = /^(?:.*?\b)?(?:hey\s+|hi\s+|ok\s+|okay\s+)?(?:aura|aurah|oura|awra|orah|aurra)\b[\s,.!:-]*|^.*?(?:آورا|اورا)[\s،,.!]*/i;

export function isMuteCommand(text: string): boolean {
  return MUTE_RE.test(text.trim());
}

export function isUnmuteCommand(text: string): boolean {
  return UNMUTE_RE.test(text.trim());
}

/**
 * If the wake word is present, return what was said after it ("" if nothing).
 * Returns null when the wake word is missing.
 */
export function afterWakeWord(text: string): string | null {
  const match = WAKE_RE.exec(text);
  if (!match) return null;
  return text.slice(match.index + match[0].length).trim();
}
