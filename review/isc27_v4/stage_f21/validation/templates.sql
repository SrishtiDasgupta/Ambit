-- Q1. Candidate origins are supported producer/consumer object joins, or an
-- ENOENT on the requested input and a connection to the configured fallback channel.
CREATE TEMP VIEW origins AS
 SELECT i.unit, w.origin FROM input i
 JOIN op o ON o.rank=i.rank AND o.path=i.path AND o.errno=0
 JOIN writer w ON w.unit=i.unit AND w.object=o.object
 UNION
 SELECT i.unit, i.fallback FROM input i
 JOIN op o ON o.rank=i.rank AND o.path=i.path AND o.errno=2
 JOIN connect c ON c.rank=i.rank AND c.endpoint=i.endpoint
 WHERE NOT EXISTS (SELECT 1 FROM op p WHERE p.rank=i.rank AND p.path=i.path AND p.errno=0);
CREATE TEMP VIEW q1 AS
 SELECT i.unit, CASE WHEN COUNT(DISTINCT r.origin)=1 THEN MIN(r.origin) END AS value
 FROM input i LEFT JOIN origins r ON r.unit=i.unit GROUP BY i.unit;

-- Q2. A queried preparation produced the object if its create was linked
-- to the consumer through a unique observed origin.
CREATE TEMP VIEW q2 AS
 SELECT p.unit, CASE WHEN a.value IS NULL THEN NULL ELSE a.value=p.producer END AS value
 FROM requested_preparation p LEFT JOIN q1 a ON a.unit=p.unit;

-- Q3. The same relation can be read in either direction. A subject with
-- multiple distinct call ancestors has no unique attribution.
CREATE TEMP VIEW q3 AS
 WITH RECURSIVE links(parent,child) AS (
   SELECT parent,child FROM edge
   UNION SELECT call,job FROM reply
   UNION SELECT s.id,'pid:'||b.child FROM span s JOIN birth b
     ON b.parent=s.executor AND b.time BETWEEN s.begin AND s.end
   UNION SELECT 'pid:'||parent,'pid:'||child FROM birth
 ), reach(call,subject) AS (
   SELECT id,id FROM call UNION
   SELECT r.call,e.child FROM reach r JOIN links e ON e.parent=r.subject
 )
 SELECT subject, CASE WHEN COUNT(DISTINCT call)=1 THEN MIN(call) END AS owner
 FROM reach GROUP BY subject;

-- Q5. Exact inventories need an independent certificate of completeness for
-- the requested scope. Descriptive witness counts alone do not supply one.
CREATE TEMP VIEW q5 AS
 SELECT s.id,(SELECT inventory FROM complete_inventory WHERE scope=s.id) AS value FROM scope s;
