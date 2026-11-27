-- 1. JOIN: tenants and properties on active leases.
SELECT t.first_name, t.last_name, p.address, p.city, l.monthly_rent
FROM tenants t
JOIN leases l USING (tenant_id)
JOIN properties p USING (property_id)
WHERE l.start_date <= CURRENT_DATE AND CURRENT_DATE < l.end_date
ORDER BY t.last_name, t.first_name, l.lease_id;

-- 2. GROUP BY and ORDER BY: every owner, including owners with no properties.
SELECT o.owner_id, o.first_name, o.last_name, COUNT(p.property_id) AS property_count
FROM owners o
LEFT JOIN properties p USING (owner_id)
GROUP BY o.owner_id
ORDER BY property_count DESC, o.last_name, o.first_name, o.owner_id;

-- 3. Subquery: properties with an advertised rent above the portfolio average.
SELECT property_id, address, city, monthly_rent
FROM properties
WHERE monthly_rent > (SELECT AVG(monthly_rent) FROM properties)
ORDER BY monthly_rent DESC, property_id;
