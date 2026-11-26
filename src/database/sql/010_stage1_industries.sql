INSERT INTO public.verticals (name)
SELECT v.name FROM (VALUES ('Apparel'), ('Beauty & Fitness'), ('Home & Garden')) AS v(name)
WHERE NOT EXISTS (SELECT 1 FROM public.verticals x WHERE lower(btrim(x.name)) = lower(v.name));

INSERT INTO public.subverticals (vertical_id, name)
SELECT x.vertical_id, s.sub
FROM (VALUES
    ('Apparel', 'Athletic Apparel'), ('Apparel', 'Children''s Clothing'), ('Apparel', 'Clothing Accessories'),
    ('Apparel', 'Footwear'), ('Apparel', 'Undergarments'), ('Apparel', 'Women''s Clothing'), ('Apparel', 'Other'),
    ('Beauty & Fitness', 'Face & Body Care'), ('Beauty & Fitness', 'Spas & Beauty Services'),
    ('Home & Garden', 'Bed & Bath'), ('Home & Garden', 'Home & Interior Decor'), ('Home & Garden', 'Home Appliances'),
    ('Home & Garden', 'Home Furnishings'), ('Home & Garden', 'Home Improvement'), ('Home & Garden', 'Kitchen & Dining')
) AS s(vertical, sub)
JOIN public.verticals x ON lower(btrim(x.name)) = lower(s.vertical)
WHERE NOT EXISTS (
    SELECT 1 FROM public.subverticals y WHERE y.vertical_id = x.vertical_id AND lower(btrim(y.name)) = lower(s.sub)
);
