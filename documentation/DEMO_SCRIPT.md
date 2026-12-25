# Demo script

About five minutes. Start the server and download the models beforehand.

| # | Show | Say |
| --- | --- | --- |
| 1 | First page, scroll slowly | One real house, from photo to bill. The ₹76,779 is the app's own estimate |
| 2 | Choose `sample_data/house_gujarat_parapet.jpg` | No account needed. File, size and quality are checked, location data is removed |
| 3 | Sections appear by themselves | Pretrained models run on this server. No key, no upload elsewhere |
| 4 | Delete a wrong section, magic select the pillar, draw a wall | The user has the last word. It finds 26 of 38 windows and doors, not all |
| 5 | Type `modern look under ₹60,000` | AI reads the sentence. Code finds the best design inside the limit, with exact prices |
| 6 | Open **How this was worked out** | Nothing is hidden |
| 7 | Change the pillar to stone by hand | Every material shows its price for this pillar |
| 8 | Switch to 3D and drag | Depth from one photo. Marked walls are made flat with a plane fit |
| 9 | Compare two designs | |
| 10 | Cost: measure the door as 7 ft, change a rate | One real length corrects every size. The total follows |
| 11 | Report, download the PDF | Advisory, not a quotation |
| 12 | How it works | What we measured, and where it fails |

**Likely questions**

- *Why not let the AI choose the materials and the price?* It could name a wrong price or go over the limit. Here that is impossible, because it never sees a price.
- *How do you know the search is right?* It was compared with trying every combination, 500 times.
- *How accurate are the areas?* It depends on the reference. One real measurement helps, and four corners help with angled photos. It has not been checked against a survey.
- *What happens without a key or without internet?* Everything works once the models are downloaded. Only the photorealistic version is hidden.
- *What would you do next?* Train the detector on Indian houses. Finding pillars and separate walls is the weakest part.
