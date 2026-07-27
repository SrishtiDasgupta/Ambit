CC = gcc
CFLAGS = -shared -fPIC -Wall -Wextra -O2
LDFLAGS = -ldl -lpthread

ALL = network_intercept.so filesystem_intercept.so

all: $(ALL)

network_intercept.so: network_intercept.c
	$(CC) $(CFLAGS) -o $@ $< $(LDFLAGS)

filesystem_intercept.so: filesystem_intercept.c
	$(CC) $(CFLAGS) -o $@ $< $(LDFLAGS)

clean:
	rm -f $(ALL)

.PHONY: all clean
