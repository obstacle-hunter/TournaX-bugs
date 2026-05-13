import { Router, type IRouter, type Request, type Response } from "express";
import { db } from "@workspace/db";
import { postsTable, usersTable, postLikesTable, postCommentsTable, postMentionsTable } from "@workspace/db/schema";
import { eq, sql, desc, and, inArray } from "drizzle-orm";
import { requireAuth } from "./auth";

const router: IRouter = Router();

const POST_COST_SILVER = 10;

function extractMentions(caption: string | null): string[] {
  if (!caption) return [];
  const matches = caption.match(/@([a-zA-Z0-9_]+)/g) || [];
  return [...new Set(matches.map((m) => m.slice(1).toLowerCase()))];
}

async function enrichPosts(posts: any[], currentUserId: number) {
  return Promise.all(posts.map(async (post) => {
    const [likesResult] = await db
      .select({ count: sql<number>`count(*)::int` })
      .from(postLikesTable)
      .where(eq(postLikesTable.postId, post.id));

    const [commentsResult] = await db
      .select({ count: sql<number>`count(*)::int` })
      .from(postCommentsTable)
      .where(eq(postCommentsTable.postId, post.id));

    let isLiked = false;
    if (currentUserId) {
      const [like] = await db
        .select({ id: postLikesTable.id })
        .from(postLikesTable)
        .where(and(eq(postLikesTable.postId, post.id), eq(postLikesTable.userId, currentUserId)));
      isLiked = !!like;
    }

    const mentionRows = await db
      .select({ handle: usersTable.handle, name: usersTable.name })
      .from(postMentionsTable)
      .leftJoin(usersTable, eq(postMentionsTable.mentionedUserId, usersTable.id))
      .where(eq(postMentionsTable.postId, post.id));

    const isMentioned = mentionRows.some((m) => m.handle && currentUserId
      ? mentionRows.find((r) => r.handle)
      : false);

    return {
      ...post,
      likesCount: likesResult?.count ?? 0,
      commentsCount: commentsResult?.count ?? 0,
      isLiked,
      mentionedHandles: mentionRows.map((m) => m.handle).filter(Boolean),
    };
  }));
}

router.get("/posts", requireAuth, async (req: Request, res: Response) => {
  const limit = Math.min(parseInt((req.query.limit as string) || "20"), 50);
  const offset = parseInt((req.query.offset as string) || "0");
  const filterUserId = req.query.userId ? parseInt(req.query.userId as string) : null;
  const filterMediaType = req.query.mediaType as string | undefined;
  const currentUser = (req as any).user;

  const conditions = [];
  if (filterUserId) conditions.push(eq(postsTable.userId, filterUserId));
  if (filterMediaType) conditions.push(eq(postsTable.mediaType, filterMediaType));

  const posts = await db.select({
    id: postsTable.id,
    userId: postsTable.userId,
    imageUrl: postsTable.imageUrl,
    mediaType: postsTable.mediaType,
    caption: postsTable.caption,
    createdAt: postsTable.createdAt,
    userName: usersTable.name,
    userHandle: usersTable.handle,
    userAvatar: usersTable.avatar,
  }).from(postsTable)
    .leftJoin(usersTable, eq(postsTable.userId, usersTable.id))
    .where(conditions.length > 0 ? and(...conditions) : undefined)
    .orderBy(desc(postsTable.createdAt))
    .limit(limit)
    .offset(offset);

  const enriched = await enrichPosts(posts, currentUser?.id);
  res.json(enriched);
});

router.get("/posts/mentions", requireAuth, async (req: Request, res: Response) => {
  const currentUser = (req as any).user;
  const limit = Math.min(parseInt((req.query.limit as string) || "20"), 50);

  const mentionRows = await db
    .select({ postId: postMentionsTable.postId })
    .from(postMentionsTable)
    .where(eq(postMentionsTable.mentionedUserId, currentUser.id));

  if (mentionRows.length === 0) {
    res.json([]);
    return;
  }

  const postIds = mentionRows.map((r) => r.postId);
  const posts = await db.select({
    id: postsTable.id,
    userId: postsTable.userId,
    imageUrl: postsTable.imageUrl,
    mediaType: postsTable.mediaType,
    caption: postsTable.caption,
    createdAt: postsTable.createdAt,
    userName: usersTable.name,
    userHandle: usersTable.handle,
    userAvatar: usersTable.avatar,
  }).from(postsTable)
    .leftJoin(usersTable, eq(postsTable.userId, usersTable.id))
    .where(inArray(postsTable.id, postIds))
    .orderBy(desc(postsTable.createdAt))
    .limit(limit);

  const enriched = await enrichPosts(posts, currentUser.id);
  res.json(enriched);
});

router.post("/posts", requireAuth, async (req: Request, res: Response) => {
  const user = (req as any).user;
  if (user.role !== "player") {
    res.status(403).json({ error: "Only players can post" });
    return;
  }

  const { imageUrl, mediaType, caption } = req.body;
  if (!imageUrl) {
    res.status(400).json({ error: "imageUrl is required" });
    return;
  }

  let resolvedMediaType: string;
  if (mediaType === "clip") resolvedMediaType = "clip";
  else if (mediaType === "stream") resolvedMediaType = "stream";
  else resolvedMediaType = "image";

  const captionStr = caption ? String(caption).trim() : null;
  const mentionHandles = extractMentions(captionStr);

  const isStream = resolvedMediaType === "stream";

  if (!isStream) {
    const currentSilver = user.silverCoins ?? 0;
    if (currentSilver < POST_COST_SILVER) {
      res.status(400).json({ error: `You need ${POST_COST_SILVER} Silver Coins to post. You have ${currentSilver}.` });
      return;
    }
  }

  await db.transaction(async (tx) => {
    if (!isStream) {
      const deductResult = await tx.execute(
        sql`UPDATE users SET silver_coins = silver_coins - ${POST_COST_SILVER} WHERE id = ${user.id} AND silver_coins >= ${POST_COST_SILVER} RETURNING silver_coins`
      );
      if (!deductResult.rows || deductResult.rows.length === 0) {
        throw new Error("Insufficient silver coins");
      }
    }

    const [newPost] = await tx.insert(postsTable).values({
      userId: user.id,
      imageUrl: String(imageUrl).trim(),
      mediaType: resolvedMediaType,
      caption: captionStr,
    }).returning({ id: postsTable.id });

    if (mentionHandles.length > 0) {
      const mentionedUsers = await tx
        .select({ id: usersTable.id })
        .from(usersTable)
        .where(inArray(sql`lower(handle)`, mentionHandles));

      if (mentionedUsers.length > 0) {
        await tx.insert(postMentionsTable).values(
          mentionedUsers
            .filter((u) => u.id !== user.id)
            .map((u) => ({ postId: newPost.id, mentionedUserId: u.id }))
        ).onConflictDoNothing();
      }
    }
  });

  res.json({ success: true, message: isStream ? "Stream shared!" : `Post shared! ${POST_COST_SILVER} Silver Coins deducted.` });
});

router.delete("/posts/:id", requireAuth, async (req: Request, res: Response) => {
  const user = (req as any).user;
  const postId = parseInt(req.params.id);
  if (isNaN(postId)) { res.status(400).json({ error: "Invalid post id" }); return; }

  const [post] = await db.select({ userId: postsTable.userId }).from(postsTable).where(eq(postsTable.id, postId));
  if (!post) { res.status(404).json({ error: "Post not found" }); return; }
  if (post.userId !== user.id && user.role !== "admin") {
    res.status(403).json({ error: "Not authorized to delete this post" });
    return;
  }

  await db.delete(postMentionsTable).where(eq(postMentionsTable.postId, postId));
  await db.delete(postCommentsTable).where(eq(postCommentsTable.postId, postId));
  await db.delete(postLikesTable).where(eq(postLikesTable.postId, postId));
  await db.delete(postsTable).where(eq(postsTable.id, postId));

  res.json({ success: true });
});

router.post("/posts/:id/like", requireAuth, async (req: Request, res: Response) => {
  const user = (req as any).user;
  const postId = parseInt(req.params.id);
  if (isNaN(postId)) { res.status(400).json({ error: "Invalid post id" }); return; }

  const [existing] = await db
    .select({ id: postLikesTable.id })
    .from(postLikesTable)
    .where(and(eq(postLikesTable.postId, postId), eq(postLikesTable.userId, user.id)));

  if (existing) {
    await db.delete(postLikesTable).where(eq(postLikesTable.id, existing.id));
    res.json({ liked: false });
  } else {
    await db.insert(postLikesTable).values({ postId, userId: user.id });
    res.json({ liked: true });
  }
});

router.get("/posts/:id/comments", requireAuth, async (req: Request, res: Response) => {
  const postId = parseInt(req.params.id);
  if (isNaN(postId)) { res.status(400).json({ error: "Invalid post id" }); return; }

  const comments = await db.select({
    id: postCommentsTable.id,
    postId: postCommentsTable.postId,
    userId: postCommentsTable.userId,
    content: postCommentsTable.content,
    createdAt: postCommentsTable.createdAt,
    userName: usersTable.name,
    userHandle: usersTable.handle,
    userAvatar: usersTable.avatar,
  }).from(postCommentsTable)
    .leftJoin(usersTable, eq(postCommentsTable.userId, usersTable.id))
    .where(eq(postCommentsTable.postId, postId))
    .orderBy(postCommentsTable.createdAt);

  res.json(comments);
});

router.post("/posts/:id/comments", requireAuth, async (req: Request, res: Response) => {
  const user = (req as any).user;
  const postId = parseInt(req.params.id);
  if (isNaN(postId)) { res.status(400).json({ error: "Invalid post id" }); return; }

  const { content } = req.body;
  if (!content?.trim()) { res.status(400).json({ error: "Content is required" }); return; }

  const [comment] = await db
    .insert(postCommentsTable)
    .values({ postId, userId: user.id, content: content.trim() })
    .returning();

  res.json({
    ...comment,
    userName: user.name,
    userHandle: user.handle,
    userAvatar: user.avatar,
  });
});

export default router;
