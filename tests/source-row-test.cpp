#include <cassert>
#include "MatcSourceList.h"

static int sends;
bool countForward(const matc::Track &) { ++sends; return true; }

int main()
{
    matc::SourceList list;
    matc::Track item{};
    item.version = 1;
    item.id = 4;
    item.remainingMs = 3000;
    item.length = 1;
    item.label[0] = 'X';
    list.setStreaming(true);
    assert(list.receive(item, 1000, countForward));
    assert(sends == 1);
    item.remainingMs = 1500;
    assert(list.receive(item, 2500, countForward));
    assert(list.ageMs(0, 2500) == 1500);
    list.expire(4000);
    assert(list.count() == 1 && list.freshCount(4000) == 0);
    list.expire(90999);
    assert(list.count() == 1 && list.ageMs(0, 90999) == 89999);
    list.expire(91000);
    assert(list.count() == 0 && sends == 2);

    item.remainingMs = 3000;
    assert(list.receive(item, 100000, countForward));
    list.expire(161000);
    assert(list.count() == 1 && list.freshCount(161000) == 0);
    assert(list.receive(item, 161000, countForward));
    assert(list.count() == 1 && list.ageMs(0, 161000) == 0);
    assert(list.freshCount(161000) == 1 && sends == 4);
}
