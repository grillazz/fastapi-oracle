# fastapi-oracle


### Short URL for Oracle Repo
https://container-registry.oracle.com/ords/ocr/ba/database/express

### Add Oracle User and Table                                                                                                                                                                                                                                                                                                   
```oraclesqlplus
ALTER SESSION SET "_ORACLE_SCRIPT"=true;
CREATE USER pytia IDENTIFIED BY pass;

GRANT CONNECT, RESOURCE TO pytia;

ALTER USER pytia QUOTA UNLIMITED ON USERS;

CREATE TABLE adolf (
    col_1 VARCHAR2(255) NOT NULL,
    col_2 JSON NOT NULL
);
SELECT col_1, JSON_SERIALIZE(col_2) FROM adolf;
```


(fastapi-oracle) waco@Mac app % python perf.py --concurrency 10 --requests 10000 --batch-size 50