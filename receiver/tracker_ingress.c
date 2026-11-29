#define _DEFAULT_SOURCE
#include <arpa/inet.h>
#include <errno.h>
#include <fcntl.h>
#include <linux/filter.h>
#include <linux/if_ether.h>
#include <linux/if_packet.h>
#include <net/if.h>
#include <poll.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <sys/socket.h>
#include <termios.h>
#include <unistd.h>

enum { TRACK_SIZE = 129, MAX_DATAGRAM = 8192 };

static int write_all(int fd, const uint8_t *data, size_t length)
{
    while (length) {
        ssize_t written = write(fd, data, length);
        if (written < 0 && errno == EINTR) continue;
        if (written <= 0) return -1;
        data += written;
        length -= (size_t)written;
    }
    return 0;
}

static int forward_track(int uart, const uint8_t *track)
{
    if (track[0] != 1 || !(track[1] | track[2] | track[3] | track[4]) ||
        track[31] || !track[32] || track[32] > 96) return 0;
    unsigned lifetime = track[5] | (track[6] << 8);
    if (!lifetime || lifetime > 3000) return 0;
    uint8_t frame[TRACK_SIZE + 9] = {0xfe, 0xef, 0xf0, 0, TRACK_SIZE};
    unsigned sum = 0;
    memcpy(frame + 5, track, TRACK_SIZE);
    for (size_t i = 0; i < TRACK_SIZE; ++i) sum += track[i];
    frame[TRACK_SIZE + 5] = sum >> 8;
    frame[TRACK_SIZE + 6] = sum;
    frame[TRACK_SIZE + 7] = '\r';
    frame[TRACK_SIZE + 8] = '\n';
    return write_all(uart, frame, sizeof(frame));
}

static void emit_ipv4(const uint8_t *data, size_t count, int ifindex)
{
    if (count < 28 || (data[0] >> 4) != 4 || data[9] != 17 ||
        ((data[6] & 0x3f) || data[7])) return;
    size_t header = (data[0] & 15) * 4;
    if (header < 20 || (size_t)count < header + 8) return;
    const uint8_t *udp = data + header;
    unsigned port = (udp[2] << 8) | udp[3];
    size_t length = (udp[4] << 8) | udp[5];
    if (port != 4242 && port != 6969 && port != 14550 && port != 9100) return;
    if (length < 8 || length > MAX_DATAGRAM + 8 || header + length > (size_t)count) return;
    unsigned source_port = (udp[0] << 8) | udp[1];
    printf("%u %d %u.%u.%u.%u:%u ", port, ifindex,
           data[12], data[13], data[14], data[15], source_port);
    for (size_t i = 8; i < length; ++i) printf("%02x", udp[i]);
    puts("");
    fflush(stdout);
}

static void read_network(int packet)
{
    uint8_t data[MAX_DATAGRAM + 68];
    struct sockaddr_ll link;
    socklen_t link_size = sizeof(link);
    ssize_t count = recvfrom(packet, data, sizeof(data), 0,
                             (struct sockaddr *)&link, &link_size);
    if (count > 0 && link.sll_pkttype != PACKET_OUTGOING)
        emit_ipv4(data, (size_t)count, link.sll_ifindex);
}

static int open_ethernet_egress(void)
{
    unsigned index = if_nametoindex("eth0");
    if (!index) return -1;
    // Linux delivers outgoing copies only to all-protocol packet taps.
    int fd = socket(AF_PACKET, SOCK_RAW | SOCK_CLOEXEC, 0);
    if (fd < 0) return -1;
    struct sock_filter code[] = {
        BPF_STMT(BPF_LD | BPF_W | BPF_ABS, SKF_AD_OFF + SKF_AD_PKTTYPE),
        BPF_JUMP(BPF_JMP | BPF_JEQ | BPF_K, PACKET_OUTGOING, 0, 1),
        BPF_STMT(BPF_RET | BPF_K, MAX_DATAGRAM + 90),
        BPF_STMT(BPF_RET | BPF_K, 0)
    };
    struct sock_fprog filter = {.len = sizeof(code) / sizeof(code[0]), .filter = code};
    struct sockaddr_ll link = {
        .sll_family = AF_PACKET, .sll_protocol = htons(ETH_P_ALL), .sll_ifindex = (int)index
    };
    if (setsockopt(fd, SOL_SOCKET, SO_ATTACH_FILTER, &filter, sizeof(filter)) == 0 &&
        bind(fd, (struct sockaddr *)&link, sizeof(link)) == 0) return fd;
    int error = errno;
    close(fd);
    errno = error;
    return -1;
}

static void read_ethernet_egress(int fd, int capture_only)
{
    uint8_t frame[MAX_DATAGRAM + 90];
    struct sockaddr_ll link;
    socklen_t link_size = sizeof(link);
    ssize_t count = recvfrom(fd, frame, sizeof(frame), 0,
                             (struct sockaddr *)&link, &link_size);
    if (count < ETH_HLEN || link.sll_pkttype != PACKET_OUTGOING) return;
    size_t ip = ETH_HLEN;
    unsigned type = ((unsigned)frame[12] << 8) | frame[13];
    while (type == ETH_P_8021Q || type == ETH_P_8021AD) {
        if ((size_t)count < ip + 4) return;
        type = ((unsigned)frame[ip + 2] << 8) | frame[ip + 3];
        ip += 4;
    }
    if (type == ETH_P_IP)
        emit_ipv4(frame + ip, (size_t)count - ip,
                  capture_only ? -link.sll_ifindex : link.sll_ifindex);
}

int main(int argc, char **argv)
{
    int capture_only = argc == 2 && strcmp(argv[1], "--capture-only") == 0;
    if (argc != 1 && !capture_only) return 2;
    if (capture_only) {
        int packet = socket(AF_PACKET, SOCK_DGRAM | SOCK_CLOEXEC, htons(ETH_P_IP));
        if (packet < 0) { perror("passive IPv4 receive socket"); return 1; }
        int egress = open_ethernet_egress();
        if (egress < 0) perror("passive Ethernet egress socket");
        struct pollfd descriptors[] = {{packet, POLLIN, 0}, {egress, POLLIN, 0}};
        puts("TRACKER_CAPTURE_READY");
        fflush(stdout);
        for (;;) {
            if (poll(descriptors, 2, -1) < 0) {
                if (errno == EINTR) continue;
                return 1;
            }
            if (descriptors[0].revents & POLLIN) read_network(packet);
            if (descriptors[1].revents & POLLIN) read_ethernet_egress(egress, 1);
        }
    }
    int uart = open("/dev/ttyS0", O_WRONLY | O_NOCTTY | O_CLOEXEC);
    if (uart < 0) { perror("panel UART"); return 1; }
    struct termios original, config;
    if (tcgetattr(uart, &original) < 0) { perror("read UART settings"); return 1; }
    config = original;
    cfmakeraw(&config);
    cfsetispeed(&config, B115200);
    cfsetospeed(&config, B115200);
    if (tcsetattr(uart, TCSANOW, &config) < 0) { perror("configure UART"); return 1; }

    int packet = socket(AF_PACKET, SOCK_DGRAM | SOCK_CLOEXEC, htons(ETH_P_IP));
    if (packet < 0) { perror("passive IPv4 receive socket"); return 1; }
    int egress = open_ethernet_egress();
    if (egress < 0) perror("passive Ethernet egress socket");
    struct pollfd descriptors[] = {
        {STDIN_FILENO, POLLIN, 0}, {packet, POLLIN, 0}, {egress, POLLIN, 0}
    };
    uint8_t track[TRACK_SIZE];
    size_t used = 0;
    fprintf(stderr, "TRACKER_INGRESS_READY\n");
    for (;;) {
        if (poll(descriptors, 3, -1) < 0) {
            if (errno == EINTR) continue;
            break;
        }
        if (descriptors[0].revents & (POLLIN | POLLHUP)) {
            ssize_t count = read(STDIN_FILENO, track + used, sizeof(track) - used);
            if (count <= 0) break;
            used += (size_t)count;
            if (used == sizeof(track)) {
                if (forward_track(uart, track) < 0) break;
                used = 0;
            }
        }
        if (descriptors[1].revents & POLLIN) read_network(packet);
        if (descriptors[2].revents & POLLIN) read_ethernet_egress(egress, 0);
    }
    if (egress >= 0) close(egress);
    tcsetattr(uart, TCSANOW, &original);
    close(packet);
    close(uart);
    return 0;
}
