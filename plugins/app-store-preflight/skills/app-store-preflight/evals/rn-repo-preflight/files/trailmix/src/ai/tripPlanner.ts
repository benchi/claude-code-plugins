import OpenAI from 'openai';
const client = new OpenAI({ apiKey: 'sk-proj-FAKE0KEY0FOR0TESTS0ONLY0000000' });
export async function planTrip(userProfile, prompt) {
  return client.chat.completions.create({ model: 'gpt-5', messages: [{ role: 'user', content: JSON.stringify(userProfile) + prompt }] });
}
