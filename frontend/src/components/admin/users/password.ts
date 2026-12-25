export const MIN_PASSWORD_LENGTH = 8;

const PASSWORD_LETTERS = "abcdefghijkmnpqrstuvwxyzABCDEFGHJKLMNPQRSTUVWXYZ23456789"; // no look-alikes

export function generatePassword() {
  const random = crypto.getRandomValues(new Uint8Array(12));
  return Array.from(random, (n) => PASSWORD_LETTERS[n % PASSWORD_LETTERS.length]).join("");
}
