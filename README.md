# Sir Edward's Restaurant website

A static website made of plain HTML, CSS and JavaScript. It needs no build step: open `index.html` in a browser, or upload the folder to any web host.

## Folder structure

```
sir_edward's_restaurant/
├── index.html            Homepage: hero, features, chef's specials, about, contact bar
├── menu.html             Menu (food and drinks) with online ordering
├── track.html            The customer's order tracking page (opened after ordering)
├── staff.html            The staff page: live orders, chime, stages (not linked from the site)
├── credits.html          Photo credits and licences
├── README.md             This file
├── supabase/
│   └── setup.sql         The ordering database: tables, access rules, menu prices
└── assets/
    ├── css/
    │   ├── base.css      Shared by every page: colours, fonts, buttons, header, contact bar, footer, form fields
    │   ├── home.css      Homepage sections only
    │   ├── menu.css      Menu page and order panel only
    │   ├── track.css     Tracking page only
    │   └── staff.css     Staff page only
    ├── js/
    │   ├── main.js       Shared by every page: phone menu, save hearts on the dish cards
    │   ├── config.js     Where orders go: the Supabase project address and publishable key
    │   ├── db.js         The connection to the ordering database, shared by the pages below
    │   ├── order.js      Online ordering on the menu page
    │   ├── track.js      The tracking page
    │   └── staff.js      The staff page
    └── images/
        ├── favicon.svg   Browser tab icon
        └── photos/       Dish and dining room photos, named by what they show
            └── credits.json   Who took each photo, and its licence
```

Each page loads `base.css` plus its own stylesheet:

| Page | Styles | Scripts |
|---|---|---|
| index.html | base.css, home.css | main.js |
| menu.html | base.css, menu.css | config.js, db.js, main.js, order.js |
| track.html | base.css, track.css | config.js, db.js, main.js, track.js |
| staff.html | base.css, staff.css | config.js, db.js, staff.js |
| credits.html | base.css | main.js |

menu.html, track.html and staff.html also load the Supabase library from a CDN (cdn.jsdelivr.net).

## Online ordering

Orders are stored in a Supabase project (a hosted database). Customers order on the menu page and follow their order on `track.html`. **Track Order** in every page's menu bar opens their latest order on the phone or computer they ordered from; anywhere else, they enter the order number and the phone number they ordered with (both must match; orders from the last 7 days). The number alone isn't enough, because order numbers run in sequence and anyone could guess one. Staff see new orders on `staff.html` as they arrive, with a chime that repeats until someone confirms the order, and move each order through its stages:

New → Confirmed → Preparing → Ready → Out for delivery (delivery only) → Delivered or Collected. Any order can be cancelled; cancelled and finished orders can be restored or reopened from "Finished today".

The database works out every price and total itself from the `menu_items` table, so a customer can't change what they pay. Customers can only place orders and see their own (through the private link on their tracking page). Only staff can see or change orders. Every stage change is logged in `order_events` with the staff member's name.

### Setting it up (once)

1. **Run the database setup.** In Supabase, open **SQL Editor → New query**, paste the whole of `supabase/setup.sql`, and press **Run**. It's safe to run again: it keeps the orders and staff already there. Run it again whenever `setup.sql` changes.
2. **Connect the site.** In **Project Settings → API keys**, copy the **publishable key** (`sb_publishable_…`; on older projects, the **anon public** key) into `supabaseKey` in `assets/js/config.js`. The project URL is already there. Never put the secret key, the service_role key or the database password in this file: everyone who visits the site can read it.
3. **Stop strangers creating accounts.** In **Authentication → Sign In / Providers**, turn off **Allow new users to sign up**. (Even if someone did sign up, they would see nothing unless they're on the staff list.)
4. **Add the staff** (see below), upload the site, and test an order end to end.

Location sharing ("Use my current location") and the staff page's screen-stays-on both need the site on `https://`.

### Staff

- **Add someone:** in Supabase, **Authentication → Users → Add user → Create new user** with their email and a password, ticking **Auto Confirm User**. Then in the SQL Editor run this, with their name and that email (copy the line only, not the box around it):

  ```sql
  insert into public.staff (user_id, name) select id, 'Ama' from auth.users where email = 'ama@example.com';
  ```

  Supabase should say 1 row. 0 rows means no user with that email exists yet in Authentication → Users.
- **Remove someone:** they lose access immediately.

  ```sql
  update public.staff set active = false where name = 'Ama';
  ```
- **Forgotten password:** a manager sets a new one in **Authentication → Users**.
- **Using the staff page:** open `staff.html` (for example `https://your-site/staff.html`) on the kitchen tablet or PC, sign in, and tap **Start taking orders**. That tap is needed because browsers only allow sound after one. Keep the page open. The green **Live** dot shows it's connected; if it says **Reconnecting…**, the page still re-checks every 30 seconds.
- **The board:** one column per stage; each column scrolls on its own, so a busy evening stays on one screen. Cards show the number, how long ago it was ordered, a "For 19:30" tag for timed orders, the dishes and any note, with one button for the next stage. A New order turns red after 5 minutes. Tap a card (or the customer's name on it) for the whole order: customer, phone, address and map pin, total, the history of who moved it when, **Back a step** and **Cancel order**.
- **Finding an order:** type its number, the customer's name or part of their phone number in the search box. Delivered, collected and cancelled orders are under **Finished today**, where they can be reopened or restored.

### Changing prices or the menu

Prices live in two places: the page (`menu.html`, and the homepage for the lasagne, rib-eye and burger) and the database table `menu_items` (**Table Editor → menu_items**). Change both. The database's price is the one charged. To stop a dish being ordered online, set `available` to false. A new dish needs a row in `menu_items` with the same id as its `data-id` on the page.

The delivery fee is `delivery_fee` in the `shop_settings` table; `DELIVERY_FEE` in `assets/js/order.js` only sets what the order panel shows, so keep them the same.

## Common changes

- **Colours and fonts:** edit the `:root` block at the top of `assets/css/base.css`. Change `--orange` to recolour the accent on every page.
- **Add a dish:** in `menu.html`, copy one `<li class="mdish" …>` block inside `<ul class="mlist">`. Give it a new `data-id`, and update `data-name`, `data-price`, the photo, the name, the description and the price. The ordering picks it up automatically.
- **Add a drink:** copy one `<li class="drink" …>` block in the drinks group you want. Drinks without `data-dish` (wine and beer) are shown but can't be ordered online.
- **Swap a photo:** save the new photo in `assets/images/photos/` at 500px and 960px wide (for example `lasagne-500.jpg` and `lasagne-960.jpg`), then point the page at it.

## Before going live

These are placeholders to replace with real details:

- **Ordering:** finish "Setting it up" under Online ordering above. Until `supabaseKey` is filled in, "Place order" asks customers to phone instead.
- **Delivery fee:** $3.50 for now, in the database's `shop_settings` and `DELIVERY_FEE` in `assets/js/order.js`.
- **"Use my current location":** under the delivery address. It adds a Google Maps link to the guest's location to the order email. Browsers only share a location with a secure page, so the button appears only once the site is on `https://` (it is hidden when `menu.html` is opened straight from a computer). If the location is accurate to 100 m or better (`ACCURATE` in `assets/js/order.js`), the typed address becomes optional. A phone's first reading is often rough, so the button keeps listening for up to 10 seconds (`LISTEN_MS`) and uses the most accurate reading, stopping early once one is within `ACCURATE`.
- **Prices:** on both pages. The lasagne, rib-eye and burger appear on both, so keep them the same.
- **Contact details:** the address, opening hours and phone numbers in the orange contact bar on `index.html` and `menu.html`, and the phone number on `track.html`.
- **Ratings, review counts and the "10+ Years of Experience" badge** on `index.html`.
- **Social links:** the Facebook, Instagram and Pinterest icons link to `#`.
- **Photos:** free stand-ins from Wikimedia Commons. Some licences (CC BY, CC BY-SA) require credit, so either link to `credits.html` from the site or replace them with your own photos.
- **Gallery:** the menu's Gallery link points to the About section until a gallery exists.
