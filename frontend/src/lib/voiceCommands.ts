/**
 * Phrases the voice layer handles itself (they never go to the AI):
 * mute / unmute listening, and the wake word "Alexa".
 */

const MUTE_RE =
  /^(?:(?:hey|ok|okay)\s+)?(?:(?:alexa|aleksa|elexa)[\s,]+)?(?:mute|mute\s+(?:ho\s+)?ja(?:o|ao)?|mute\s+kar\s*(?:do|lo)|chup\s+(?:ho\s+)?ja(?:o|ao)?|chup\s+karo|mat\s+suno|ab\s+mat\s+suno|stop\s+listening|sunna\s+band\s+karo|so\s+ja(?:o|ao)?)[\s.!]*$|^\s*(?:خاموش(?:\s*ہو\s*جاؤ)?|میوٹ(?:\s*ہو\s*جاؤ)?)[\s.!۔]*$/i;

/** Whole-sentence commands only, so "hey Alexa, what's the time?" is still a normal request. */
const UNMUTE_RE =
  /^(?:(?:hey|ok|okay|hi)\s+)?(?:(?:alexa|aleksa|elexa)[\s,]*)?(?:unmute|un\s*mute(?:\s+karo)?|(?:ab\s+)?(?:mujhe|mujhay|mujy|mjhe|mujhko)\s+suno|suno|wapis\s+suno|start\s+listening|wake\s+up)(?:[\s,]+(?:alexa|aleksa|elexa))?[\s.!]*$|^(?:hey|ok|okay|hi)\s+(?:alexa|aleksa|elexa)[\s.!]*$|^\s*(?:(?:اب\s*)?(?:مجھے\s*)?سنو|(?:الیکسا\s*)?سنو|ان\s*میوٹ)[\s.!۔]*$/i;

/** Speech recognition writes "Alexa" in several ways. */
const WAKE_RE = /^(?:.*?\b)?(?:hey\s+|hi\s+|ok\s+|okay\s+)?(?:alexa|alexaa|aleksa|alexah|elexa|allexa|alyxa|alexia)\b[\s,.!:-]*|^.*?(?:الیکسا|الکسا|ایلیکسا|الیکزا)[\s،,.!]*/i;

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

/**
 * Short music controls that work during music mode even without saying "Alexa" first
 * ("pause karo", "agla gaana", "awaz kam karo"). Only whole short sentences count, so
 * song lyrics rarely match.
 */
const MUSIC_CONTROL_RE =
  /^\W*(?:(?:gaana|gana|song|music|video)\s+)?(?:pause|ruko|roko|rok\s*do|band\s*kar\s*do|band\s*karo|stop|resume|next|agla|agli|previous|pichla|volume|awaz|aawaz|awaaz|sound)\b[\w\s]*$/i;

export function isMusicControl(text: string): boolean {
  return text.trim().split(/\s+/).length <= 5 && MUSIC_CONTROL_RE.test(text);
}

/** "pause / ruko / band karo / stop": the music stops, so music mode can end. */
export function stopsMusic(text: string): boolean {
  return /\b(?:pause|ruko|roko|rok\s*do|band|stop)\b/i.test(text);
}
