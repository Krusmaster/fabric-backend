---
title: Your AI Assistant Can Write a Join. Who Counts It?
date: 2026-12-22
description: Assistants propose SQL joins from column names. Connected as an MCP server, Krusgraph adds the rule and the count behind each key and relationship.
tags: MCP, AI assistants, Microsoft Fabric, Data engineering
---
# Your AI Assistant Can Write a Join. Who Counts It?

Assistants are good at proposing SQL. Ask one how two tables connect and you get a confident answer, usually from the
column names.

Sometimes it is right. The trouble is that a right answer and a wrong one look the same until someone counts them on the
rows.

## A deliberate division of work

That is the part Krusgraph takes over when you connect it to your assistant as an MCP server:

- The AI model writes the conversation.
- The keys, the relationships and the counts come from fixed rules, each one named.
- Creating anything in Fabric answers with a dry run first, and changes Fabric only after you confirm.
- No Krusgraph tool deletes an item.

So you can ask in plain words and still see the rule and the count behind the answer. Everything runs with your own
Microsoft sign-in and your own permissions in Fabric; an administrator gives consent once.

## Cards in the chat

With MCP Apps, an answer in Claude can be more than text: Krusgraph shows up as cards in the chat. You type "start" and
are led one step at a time through your tables in Microsoft Fabric: a map of how the tables connect, keys and links
counted on the rows, the traps before anything is built, and a dry run. The cards have been tried in Claude; how they
show in other MCP clients has not been tried.

No data in Fabric? Ask to be shown the synthetic shop sample, and the same steps run on synthetic data.

How to connect it: [Connect an AI tool](/docs/connect), with a page per client, and the set-up guide on
[/start](/start).

Krusgraph is in public preview. It is independent and not a Microsoft product. Open source (MIT).
