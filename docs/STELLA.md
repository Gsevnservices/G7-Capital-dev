# Stella: AI Marketing Employee

## 1. What Stella is

Stella is G7's AI Marketing Employee for shops that sell to the public: fashion, supermart and kirana,
crockery and home, food and bakery. The shop owner sends product photos from a phone. Stella returns
content that is ready to post. The public page is `stella/index.html`.

**The core promise: the product is never redrawn.** Stella cuts the real product out of the photo and
builds only the background, light, shadow and motion around it.

## 2. What the engine covers

The content engine only, in `stella-engine/`, run by hand on one computer. It uses no paid services, no
AI writing and no AI video. A free AI model that runs on the computer finds the product's outline.

## 3. Output packs

**For each product photo:**

| Output | Size | Details |
|---|---|---|
| Post, square | 1080 x 1080 JPG | Headline band, offer sticker, price block, shop strip |
| Post, tall | 1080 x 1350 JPG | Same design |
| WhatsApp Status | 1080 x 1920 JPG | Text stays out of the top 250 and bottom 350 pixels |
| HookReveal reel | 1080 x 1920 MP4 | 9 seconds |
| OfferBlast reel | 1080 x 1920 MP4 | 8 seconds; not made when there is no offer |
| Caption | Text file | Caption and hashtags in the shop's language |
| Check report | `verify.json` | Fidelity result for every picture and reel |

**For the whole folder, when it has 3 or more photos:**

| Output | Size | Details |
|---|---|---|
| Collection reel | 1080 x 1920 MP4 | 10 to 15 seconds, first 6 products |
| Carousel | 1080 x 1350 JPGs | Cover, one slide per product (up to 18), closing slide |
| Caption and check report | Text files | As above |

Reels are 30 frames a second, H.264, and silent unless the shop owner adds music.

## 4. The fidelity rule

**Rule:** the product's own pixels may only be resized evenly. No recolouring, retouching, stretching or
redrawing. Text has its own area and never covers the product.

**How it is checked:** the check opens the finished file, takes the product again from the original photo,
resizes it to the same place, and compares the two. There are two checks, because pictures and videos are
saved differently.

**Pictures: strict, pixel by pixel.** A saved picture keeps almost every pixel, so any real difference
means something is wrong. A picture passes only if:

- the average difference is 2.0 or less, on a scale of 0 to 255;
- fewer than 0.5% of product pixels differ by more than 12 in red, green or blue;
- at least 70% of the product could be compared. Soft edge pixels are left out.

**Reels: structure and colour.** Video has to be compressed, and that smooths away fine camera grain. A
pixel-by-pixel check counts lost grain as damage, and forced reels of 11 to 22 MB. The reel check asks what
matters to a customer: the same shapes, the same print and the same colours. It looks at every **hold
frame** (see section 9), and each one passes only if:

- the structure score (SSIM, measured on brightness) is 0.97 or more, where 1 is identical;
- the average red, green and blue are each within 3 of the photo;
- the average hue change is 4 degrees or less;
- at least 70% of the product could be compared.

Reels are saved at quality CRF 20 (a lower number means better quality and a bigger file). If a reel fails,
it is made once more at CRF 16.

A picture or reel that still fails goes to a `rejected` folder.

**What the check cannot see:**

- Whether the outline is right. Stella fills gaps inside the product when it was unsure about them, and
  keeps clear gaps, such as the inside of a cup handle, open. If the cut-out still misses a handle or keeps some background, the check still
  passes. Stella prints "please check" when the outline looks doubtful, but a person should look.
- Changes made later. Instagram and WhatsApp compress files again after upload.
- Reel moments between the hold frames. There the product may be moving, or a light may cross it.
- How the reel looks. The tests prove the text is readable in size, inside the safe area and off the product,
  but only a person can say whether a reel looks good.

## 5. Brand profile

One file per shop, in `stella-engine/shops/`:

| Field | Meaning |
|---|---|
| `name` | Shop name, in English or Hindi letters |
| `city` | Used in the caption, hashtags and end card |
| `language` | `english` or `hinglish`, for captions |
| `handle` | Instagram handle, can be blank |
| `accent` | Colour of the offer badge and end card |
| `accent2` | Colour of the price tag |
| `category` | `crockery`, `fashion`, `supermart` or `food` |
| `default_offer` | For example `10% OFF`, `NEW` or `COMBO`; can be blank |
| `festival` | Optional; adds festival hashtags from a short placeholder list, and turns confetti into sparkles (`diwali` also adds diyas) |

The product name and price come from the photo's file name, for example `dinner-set_rs1499.jpg`.

## 6. Category templates

One file per category, in `stella-engine/templates/`. Each sets the background colours, surface and shadow, and in
its `motion` part the moving pattern, the sticker shape and the opening lines (hooks).

| Category | Scene | Moving pattern | Sticker |
|---|---|---|---|
| Crockery | Warm home colours, round stand | Rings | Scalloped plate |
| Fashion | Plain studio wall, garment hangs | Diagonal stripes | Clothing tag |
| Supermart | Bright yellow, wide counter | Sun rays | Starburst |
| Food | Dark bakery colours, wood-coloured table | Floating lights | Seal |

## 7. Not built yet

- Posting to Instagram or YouTube
- Captions written by Claude
- Voiceover
- WhatsApp delivery
- Accounts for many shops
- Server hosting

The public page also mentions these, and the engine does not make them yet:

- Captions in Hindi (Devanagari) script
- Weekly content plan and festival calendar
- Learning from what the shop approves or rejects

## 8. OPEN DECISIONS FOR PALLAV

None of these are decided.

1. Pricing
2. Daily pack size: how many pieces a shop gets each day
3. Hosting: where the engine runs once it leaves this computer
4. Voiceover provider
5. Music source: the engine can use tracks, but none are chosen or licensed
6. Languages beyond Hindi, Hinglish and English
7. Remotion licence: free for individuals and companies of up to 3 people. A bigger company needs a paid
   licence (remotion.dev/license). Check this before Stella is sold.

## 9. v2 motion

Reels are made with Remotion 4.0.552 (fixed version, not 5.x), a free tool that draws video from code. It runs
on this computer. Nothing is uploaded.

**Who does what**

1. **Python** opens the photo, cuts out the product, and writes a job folder in `motion/public/jobs/`: the
   product picture with its original pixels, and `job.json` with every word, colour and beat time.
2. **Remotion** (`stella-engine/motion/`) reads `job.json` and draws the reel. Quality is CRF 20.
3. **Python** opens the finished reel and runs the fidelity check. If it fails, the reel is made once more at
   CRF 16. If it still fails, it goes to `rejected`.

**The product rule.** In every template the product may only be moved, resized evenly and faded.

- One function, `productBox()` in `motion/src/lib/product.ts`, decides where the product is on every frame.
- Each template lists its **hold frames**: moments when the product is still, sharp, fully visible and has
  nothing over it. Light sweeps, streaks and confetti may cross the product only between holds.
- `motion/scripts/boxes.mjs` runs that same function and tells Python where to look. The maths exists once.
  It stops with an error if the product is not still for 2 frames on each side of a hold.
- For the holds, Python prepares a copy of the product already resized to the exact size, once, from the
  original pixels. The browser then shows it as it is. This is why reels now pass at CRF 20.

**Templates**

| Template | Length | What happens | Holds |
|---|---|---|---|
| HookReveal | 9s | Hook text on the first frame; product whips in at 0.6s; light sweep; name types on; price slams in with a shake; offer sticker spins in; closer look at 1.25x; end card at 7.4s | 1.2s, 5.0s, 6.8s |
| Collection | 10 to 15s | Title card; one product per beat, hard cuts and slides in turn; all products in a grid; end card | Middle of each product, then the grid |
| OfferBlast | 8s | Giant offer on the first frame; product drops and bounces; old price is struck out; new price; stamp; confetti; end card at 6.6s | 2.2s, 6.2s |

**Words.** Only the shop file, the photo name and the fixed opening lines are used. OfferBlast works out a new
price only for offers such as `10% OFF` or `₹200 OFF`. It treats the price in the photo's name as the price
**before** the offer, and drops paise. For `NEW` or `COMBO` it shows the normal price.

**Music.** Put tracks in `stella-engine/music/` and list them in `music/index.json`. Stella picks one by
category and finds its beats. Collection cuts and the HookReveal price slam then land on beats, and the music
fades out over the end card. Without a track the reel is silent, with the same timing.

**Pictures** are made in Python, not Remotion. The strict check needs exact pixels, and Python resizes the
product once with no browser in between.
