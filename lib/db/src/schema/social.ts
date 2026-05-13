import { pgTable, text, serial, integer, timestamp, unique } from "drizzle-orm/pg-core";

export const postsTable = pgTable("posts", {
  id: serial("id").primaryKey(),
  userId: integer("user_id").notNull(),
  imageUrl: text("image_url").notNull(),
  mediaType: text("media_type").notNull().default("image"),
  caption: text("caption"),
  createdAt: timestamp("created_at").defaultNow(),
});

export const postLikesTable = pgTable("post_likes", {
  id: serial("id").primaryKey(),
  postId: integer("post_id").notNull(),
  userId: integer("user_id").notNull(),
  createdAt: timestamp("created_at").defaultNow(),
}, (t) => [unique().on(t.postId, t.userId)]);

export const postCommentsTable = pgTable("post_comments", {
  id: serial("id").primaryKey(),
  postId: integer("post_id").notNull(),
  userId: integer("user_id").notNull(),
  content: text("content").notNull(),
  createdAt: timestamp("created_at").defaultNow(),
});

export const postMentionsTable = pgTable("post_mentions", {
  id: serial("id").primaryKey(),
  postId: integer("post_id").notNull(),
  mentionedUserId: integer("mentioned_user_id").notNull(),
  createdAt: timestamp("created_at").defaultNow(),
}, (t) => [unique().on(t.postId, t.mentionedUserId)]);
