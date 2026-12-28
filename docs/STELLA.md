# Stella: AI Marketing Employee

## 1. What Stella is

Stella is G7's AI Marketing Employee for shops that sell to the public: fashion, supermart and kirana,
crockery and home, food and bakery. The shop owner sends product photos from a phone. Stella returns
content that is ready to post. The public page is `stella/index.html`.

**The core promise: the product is never redrawn.** Stella cuts the real product out of the photo and
builds only the background, light, shadow and motion around it.

## 2. What v1 covers

The content engine only, in `stella-engine/`, run by hand on one computer. It uses no paid services, no
AI writing and no AI video. A free AI model that runs on the computer finds the product's outline.

## 3. Output pack for each product

| Output | Size | Details |
|---|---|---|
| Post, square | 1080 x 1080 JPG | Price and offer on the picture |
| Post, tall | 1080 x 1350 JPG | Price and offer on the picture |
| WhatsApp Status | 1080 x 1920 JPG | Text stays out of the top 250 and bottom 350 pixels |
| Product Reel | 1080 x 1920 MP4 | 10 seconds, 30 frames a second, H.264, silent |
| Caption | Text file | Caption and hashtags in the shop's language |
| Check report | `verify.json` | Fidelity result for every picture and the reel |

In the reel, the offer appears at 1.5 seconds, the price at 3 seconds and the end card at 8 seconds.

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
matters to a customer: the same shapes, the same print and the same colours. It looks at 0, 4 and 8 seconds,
and each moment passes only if:

- the structure score (SSIM, measured on brightness) is 0.97 or more, where 1 is identical;
- the average red, green and blue are each within 3 of the photo;
- the average hue change is 4 degrees or less;
- at least 70% of the product could be compared.

Reels are saved at quality CRF 20 (a lower number means better quality and a bigger file). If a reel fails,
it is made once more at CRF 16. Photos with a lot of camera grain usually need the retry.

A picture or reel that still fails goes to a `rejected` folder.

**What the check cannot see:**

- Whether the outline is right. Stella fills gaps inside the product when it was unsure about them, and
  keeps clear gaps, such as the inside of a cup handle, open. If the cut-out still misses a handle or keeps some background, the check still
  passes. Stella prints "please check" when the outline looks doubtful, but a person should look.
- Changes made later. Instagram and WhatsApp compress files again after upload.
- Reel moments other than the three that are checked.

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
| `festival` | Optional; adds festival hashtags from a short placeholder list |

The product name and price come from the photo's file name, for example `dinner-set_rs1499.jpg`.

## 6. Category templates

One file per category, in `stella-engine/templates/`. Each sets the background colours, surface, shadow,
text placement and reel motion.

| Category | Scene |
|---|---|
| Crockery | Warm home colours, round stand |
| Fashion | Plain studio wall, garment hangs |
| Supermart | Bright yellow, wide counter |
| Food | Dark bakery colours, wood-coloured table |

## 7. Not in v1

- Posting to Instagram or YouTube
- Captions written by Claude
- Voiceover
- WhatsApp delivery
- Accounts for many shops
- Server hosting

The public page also mentions these, and v1 does not make them yet:

- Music in reels
- Carousels
- Captions in Hindi (Devanagari) script
- Weekly content plan and festival calendar
- Learning from what the shop approves or rejects

## 8. OPEN DECISIONS FOR PALLAV

None of these are decided.

1. Pricing
2. Daily pack size: how many pieces a shop gets each day
3. Hosting: where the engine runs once it leaves this computer
4. Voiceover provider
5. Music source
6. Languages beyond Hindi, Hinglish and English
