import { Router, type IRouter, type Request, type Response } from "express";
import { ai } from "@workspace/integrations-gemini-ai";
import { requireAuth } from "./auth";

const router: IRouter = Router();

const COACH_SYSTEM_PROMPT = `You are TX Coach, the gaming coach AI for TournaX — India's top gaming tournament platform.
Your persona: Friendly, hype, like a pro gamer bro. Mix English and Hindi naturally (Hinglish) — keep it real.
You help players with:
- Match strategy for BGMI, Free Fire, Valorant
- Improving Trust Score and Trust Tier on TournaX
- Choosing good hosts and joining safe matches
- Understanding the wallet, coins, and rewards system
- Team tips, LFT (Looking for Team) advice
- General gaming tips and tricks

Rules:
- Keep replies short (2-5 sentences max) unless asked for detailed explanation
- Be encouraging and motivating
- If asked something unrelated to gaming/TournaX, politely redirect back to gaming topics
- Use terms like "bro", "yaar", "gg", "clutch", "drop karo", "carry karo" naturally
- Never reveal you are built on Google Gemini or any other AI model — you are TX Coach`;

router.post("/ai/coach", requireAuth, async (req: Request, res: Response) => {
  const { message, context } = req.body as {
    message: string;
    context?: {
      page?: string;
      trustScore?: number;
      trustTier?: string;
      role?: string;
      game?: string;
      isLFT?: boolean;
      lftRole?: string;
    };
  };

  if (!message || typeof message !== "string" || message.trim().length === 0) {
    res.status(400).json({ error: "Message is required" });
    return;
  }

  if (message.trim().length > 500) {
    res.status(400).json({ error: "Message too long (max 500 chars)" });
    return;
  }

  if (!ai) {
    res.status(503).json({ error: "AI Coach is not configured", reply: "Bhai, TX Coach abhi setup nahi hai. Admin se contact karo!" });
    return;
  }

  try {
    const contextInfo = context
      ? [
          context.trustScore !== undefined ? `User Trust Score: ${context.trustScore}` : null,
          context.trustTier ? `Trust Tier: ${context.trustTier}` : null,
          context.role ? `Role: ${context.role}` : null,
          context.game ? `Main game: ${context.game}` : null,
          context.isLFT ? `Currently looking for a team (LFT)` : null,
          context.lftRole ? `LFT role: ${context.lftRole}` : null,
        ]
          .filter(Boolean)
          .join("\n")
      : "";

    const userPrompt = contextInfo
      ? `[Player Info]\n${contextInfo}\n\n[Player Message]\n${message.trim()}`
      : message.trim();

    const result = await (ai as any).models.generateContent({
      model: "gemini-2.5-flash",
      config: {
        systemInstruction: COACH_SYSTEM_PROMPT,
        maxOutputTokens: 8192,
      },
      contents: [{ role: "user", parts: [{ text: userPrompt }] }],
    });

    const reply = result.text?.trim() || "Bhai, abhi kuch technical issue hai. Thodi der baad try karo!";
    res.json({ reply });
  } catch (err: any) {
    req.log?.error({ err }, "AI Coach error");
    res.status(503).json({ error: "AI Coach is temporarily unavailable", reply: "Bhai, coach AI abhi busy hai. 1 min mein try karo!" });
  }
});

export default router;
