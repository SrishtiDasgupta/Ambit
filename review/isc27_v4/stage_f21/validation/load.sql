-- Set :facts to a facts/*.json pathname before loading this file.
CREATE TEMP TABLE fixture AS SELECT CAST(readfile(:facts) AS TEXT) AS data;
CREATE TEMP VIEW input AS SELECT json_extract(j.value,'$[0]') AS unit, json_extract(j.value,'$[1]') AS rank, json_extract(j.value,'$[2]') AS path, json_extract(j.value,'$[3]') AS endpoint, json_extract(j.value,'$[4]') AS fallback FROM fixture f, json_each(f.data,'$.inputs') j;
CREATE TEMP VIEW op AS SELECT json_extract(j.value,'$[0]') AS rank, json_extract(j.value,'$[1]') AS path, json_extract(j.value,'$[2]') AS object, json_extract(j.value,'$[3]') AS errno, json_extract(j.value,'$[4]') AS frame FROM fixture f, json_each(f.data,'$.opens') j;
CREATE TEMP VIEW writer AS SELECT json_extract(j.value,'$[0]') AS unit, json_extract(j.value,'$[1]') AS object, json_extract(j.value,'$[2]') AS origin, json_extract(j.value,'$[3]') AS frame FROM fixture f, json_each(f.data,'$.writers') j;
CREATE TEMP VIEW connect AS SELECT json_extract(j.value,'$[0]') AS rank, json_extract(j.value,'$[1]') AS endpoint, json_extract(j.value,'$[2]') AS frame FROM fixture f, json_each(f.data,'$.sockets') j;
CREATE TEMP VIEW call AS SELECT j.value AS id FROM fixture f, json_each(f.data,'$.calls') j;
CREATE TEMP VIEW edge AS SELECT json_extract(j.value,'$[0]') AS parent, json_extract(j.value,'$[1]') AS child FROM fixture f, json_each(f.data,'$.edges') j;
CREATE TEMP VIEW scope AS SELECT j.value AS id FROM fixture f, json_each(f.data,'$.scopes') j;
CREATE TEMP VIEW span AS SELECT json_extract(j.value,'$[0]') AS id, json_extract(j.value,'$[1]') AS executor, json_extract(j.value,'$[2]') AS begin, json_extract(j.value,'$[3]') AS end FROM fixture f, json_each(f.data,'$.spans') j;
CREATE TEMP VIEW birth AS SELECT json_extract(j.value,'$[0]') AS parent, json_extract(j.value,'$[1]') AS child, json_extract(j.value,'$[2]') AS time FROM fixture f, json_each(f.data,'$.births') j;
CREATE TEMP VIEW reply AS SELECT json_extract(j.value,'$[0]') AS call, json_extract(j.value,'$[1]') AS job FROM fixture f, json_each(f.data,'$.returned') j;
CREATE TEMP VIEW requested_preparation AS SELECT json_extract(j.value,'$[0]') AS unit,json_extract(j.value,'$[1]') AS producer FROM fixture f, json_each(f.data,'$.preparations') j;
CREATE TEMP TABLE complete_inventory(scope TEXT, inventory TEXT);
